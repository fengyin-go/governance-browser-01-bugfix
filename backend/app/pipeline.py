"""跨模块数据流编排：批次完成→监控联动、审计→异常、去重→导出、游标→水位。
所有持久化走 data/ 目录下的 JSON 文件。"""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.store import store

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(filename: str, payload: object) -> Path:
    path = DATA_DIR / filename
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _read_json(filename: str) -> Any:
    path = DATA_DIR / filename
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def _checksum(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def _safe_int(value: Any, default: int = 0) -> int:
    """把表单里可能出现的非数字计数安全转成 int，避免联动动作因脏数据 500。"""
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return default


# ── 1. 批次完成 → 采集监控联动 ──

def sync_monitor_on_batch_complete(batch_entry: dict[str, Any]) -> dict[str, Any]:
    """批次标记完成/校验后，刷新对应采集任务的监控指标。"""
    task_name = batch_entry.get("绑定任务", "")
    if not task_name:
        return {"ok": False, "reason": "批次缺少绑定任务"}

    batches = store.rows("batch_registry")
    task_batches = [b for b in batches if b.get("绑定任务") == task_name]
    total = len(task_batches)
    success = sum(1 for b in task_batches if b.get("status") in ("已完成", "已校验"))
    failed = sum(1 for b in task_batches if b.get("status") in ("部分失败", "全部失败"))
    success_rate = round(success / total * 100, 1) if total > 0 else 0.0
    avg_data = round(
        sum(_safe_int(b.get("记录数", 0)) for b in task_batches) / total, 1
    ) if total > 0 else 0.0
    avg_time = round(
        sum(_safe_int(b.get("成功数", 0)) for b in task_batches) * 0.12 / max(total, 1), 1
    )
    health = "正常" if success_rate >= 90 else ("预警" if success_rate >= 70 else "异常")

    monitors = store.rows("collection_monitor")
    existing = next((m for m in monitors if m.get("绑定任务") == task_name), None)
    if existing:
        existing["成功率"] = f"{success_rate}%"
        existing["平均耗时"] = f"{avg_time}s"
        existing["数据量"] = str(int(avg_data))
        existing["健康评分"] = str(success_rate)
        existing["status"] = health
        entry = existing
    else:
        entry = {
            "id": max((int(m.get("id", 0)) for m in monitors), default=0) + 1,
            "指标名称": f"{task_name}-监控",
            "绑定任务": task_name,
            "采集周期": "小时",
            "成功率": f"{success_rate}%",
            "平均耗时": f"{avg_time}s",
            "数据量": str(int(avg_data)),
            "健康评分": str(success_rate),
            "status": health,
            "pending": health != "正常",
            "abnormal": health == "异常",
        }
        monitors.append(entry)

    # 持久化监控快照
    snapshot = {
        "updated_at": _now_iso(),
        "task_name": task_name,
        "total_batches": total,
        "success_rate": success_rate,
        "data_volume": int(avg_data),
        "health": health,
    }
    _write_json(f"monitor_{task_name}.json", snapshot)
    return {"ok": True, "monitor_entry": entry, "snapshot": snapshot}


# ── 2. 质量审计 → 异常处理 ──

def audit_trigger_error(audit_entry: dict[str, Any]) -> list[dict[str, Any]]:
    """启用质量审计规则后，对关联批次执行审计并生成异常记录。"""
    task_name = audit_entry.get("绑定任务", "")
    threshold_str = audit_entry.get("阈值条件", "90")
    try:
        threshold = float(threshold_str)
    except (ValueError, TypeError):
        threshold = 90.0

    batches = store.rows("batch_registry")
    task_batches = [b for b in batches if b.get("绑定任务") == task_name]
    errors_created: list[dict[str, Any]] = []

    for batch in task_batches:
        try:
            total_records = int(batch.get("记录数", 0))
            success_records = int(batch.get("成功数", 0))
        except (ValueError, TypeError):
            continue
        if total_records == 0:
            continue
        rate = success_records / total_records * 100
        if rate < threshold:
            error_rows = store.rows("error_handler")
            err = {
                "id": max((int(e.get("id", 0)) for e in error_rows), default=0) + 1,
                "异常类型": audit_entry.get("校验维度", "数据质量"),
                "绑定批次": batch.get("批次编号", ""),
                "错误码": f"AUDIT-{audit_entry.get('id', 'UNKNOWN')}",
                "错误详情": f"成功率 {rate:.1f}% 低于阈值 {threshold}%",
                "发生时间": _now_iso(),
                "重试次数": "0",
                "处置结果": "",
                "status": "未处置",
                "pending": True,
                "abnormal": True,
            }
            error_rows.append(err)
            errors_created.append(err)  # noqa: F821

    # 持久化审计结果
    _write_json(f"audit_{task_name}.json", {
        "audit_at": _now_iso(),
        "threshold": threshold,
        "task_name": task_name,
        "errors_generated": len(errors_created),
    })
    return errors_created


# ── 3. 去重引擎 → 结果导出消费 ──

def run_dedup_and_prepare_export(dedup_entry: dict[str, Any]) -> dict[str, Any]:
    """执行去重策略，生成去重后的数据集供结果导出消费。"""
    strategy_name = dedup_entry.get("策略名称", "默认策略")
    key_combination = dedup_entry.get("唯一键组合", "id").split(",")
    window_hours = int(dedup_entry.get("时间窗口", "24"))

    # 读取所有批次数据
    batches = store.rows("batch_registry")
    now = datetime.now(timezone.utc)
    recent_batches = [
        b for b in batches
        if b.get("status") in ("已完成", "已校验", "部分失败")
    ]

    all_records: list[dict[str, Any]] = []
    for b in recent_batches:
        try:
            rec_count = int(b.get("记录数", 0))
        except (ValueError, TypeError):
            rec_count = 0
        for i in range(rec_count):
            all_records.append({
                "batch_id": b.get("批次编号", ""),
                "row_index": i,
                "task": b.get("绑定任务", ""),
                "collected_at": b.get("采集时间", ""),
            })

    # 去重
    seen = set()
    deduped: list[dict[str, Any]] = []
    for rec in all_records:
        key = "|".join(str(rec.get(k.strip(), "")) for k in key_combination)
        if key not in seen:
            seen.add(key)
            deduped.append(rec)

    # 持久化去重结果
    result = {
        "deduped_at": _now_iso(),
        "strategy": strategy_name,
        "total_before": len(all_records),
        "total_after": len(deduped),
        "deduped_count": len(all_records) - len(deduped),
        "records": deduped[:500],  # 前 500 条预览
    }
    prep_path = _write_json(f"dedup_{strategy_name}.json", result)
    result["checksum"] = _checksum(json.dumps(result["records"]))
    result["file_path"] = str(prep_path)

    # 更新去重策略命中计数
    monitors = store.rows("collection_monitor")
    dedup_hit = sum(
        1 for m in monitors
        if m.get("绑定任务") and "去重" in str(m.get("指标名称", ""))
    )
    dedup_entry["去重命中"] = str(dedup_hit)
    return result


# ── 4. 增量游标 → 批次水位 ──

def sync_cursor_to_batch(cursor_entry: dict[str, Any]) -> dict[str, Any]:
    """增量游标变化后，更新关联批次登记的水位信息。"""
    task_name = cursor_entry.get("绑定任务", "")
    current_watermark = cursor_entry.get("当前水位", "")
    prev_watermark = cursor_entry.get("上次水位", "")

    batches = store.rows("batch_registry")
    affected: list[str] = []
    for b in batches:
        if b.get("绑定任务") == task_name and b.get("status") == "进行中":
            b["校验状态"] = f"水位:{current_watermark}"
            affected.append(b.get("批次编号", ""))

    snapshot = {
        "synced_at": _now_iso(),
        "task": task_name,
        "current_watermark": current_watermark,
        "prev_watermark": prev_watermark,
        "affected_batches": affected,
    }
    _write_json(f"cursor_{task_name}.json", snapshot)
    return {"ok": True, "affected_batches": affected, "snapshot": snapshot}


# ── 5. 归档存储 → 血缘追溯 ──

def archive_and_trace_lineage(archive_entry: dict[str, Any]) -> dict[str, Any]:
    """触发归档后，生成血缘追踪记录。"""
    source = archive_entry.get("数据来源", "")
    archive_path = archive_entry.get("存储路径", f"archive/{source}")
    checksum_val = archive_entry.get("校验和", _checksum(f"{source}-{_now_iso()}"))

    # 写入归档文件
    archive_payload = {
        "archived_at": _now_iso(),
        "source": source,
        "path": archive_path,
        "checksum": checksum_val,
        "compression": archive_entry.get("压缩算法", "gzip"),
        "retention_days": _safe_int(archive_entry.get("保留天数", "90"), 90),
    }
    _write_json(f"archive_{source}.json", archive_payload)

    # 生成血缘关系
    lineage_rows = store.rows("lineage_graph")
    lineage = {
        "id": max((int(l.get("id", 0)) for l in lineage_rows), default=0) + 1,
        "关系ID": f"LN-{archive_entry.get('id', 'ARCH')}",
        "上游节点": source,
        "下游节点": f"archive:{archive_path}",
        "数据字段": "全量字段",
        "转换类型": "归档压缩",
        "关系强度": "强",
        "更新时间": _now_iso(),
        "status": "正常",
        "pending": False,
        "abnormal": False,
    }
    lineage_rows.append(lineage)

    _write_json(f"lineage_{source}.json", lineage)
    return {"ok": True, "archive_path": archive_path, "lineage_id": lineage["id"]}


# ── 6. 限速守护 → 熔断联动 ──

def rate_guard_circuit_breaker(rate_entry: dict[str, Any]) -> dict[str, Any]:
    """根据采集监控健康评分自动熔断限速规则。"""
    task_name = rate_entry.get("绑定任务", "")
    monitors = store.rows("collection_monitor")
    monitor = next((m for m in monitors if m.get("绑定任务") == task_name), None)

    if not monitor:
        return {"ok": False, "reason": "未找到关联监控"}

    try:
        health_score = float(str(monitor.get("健康评分", "100")))
    except (ValueError, TypeError):
        health_score = 100.0

    threshold_str = rate_entry.get("熔断阈值", "60")
    try:
        cb_threshold = float(threshold_str)
    except (ValueError, TypeError):
        cb_threshold = 60.0

    if health_score < cb_threshold and rate_entry.get("status") == "已生效":
        rate_entry["status"] = "已熔断"
        rate_entry["pending"] = True
        rate_entry["abnormal"] = True
        action = "熔断触发"
    elif health_score >= cb_threshold and rate_entry.get("status") == "已熔断":
        rate_entry["status"] = "已生效"
        rate_entry["pending"] = False
        rate_entry["abnormal"] = False
        action = "熔断恢复"
    else:
        action = "无需操作"

    result = {
        "action": action,
        "health_score": health_score,
        "cb_threshold": cb_threshold,
        "checked_at": _now_iso(),
    }
    _write_json(f"rate_guard_{task_name}.json", result)
    return {"ok": True, "action": action, "result": result}