"""转换流水线「关系清单」跨模块办理服务。

转换流水线发起的关系清单统一登记到结果导出工作台（内存仓库的
``relationship_list`` 表），两处页面（转换流水线、结果导出）读取同一份台账，
因此清单编号与状态天然一致。

 scope 生效优先级：

* ``freeze``（默认，页面正常发起）：发起时立即按当前图冻结交付范围，
  快照节点与完整依赖边并生成 CSV。之后补登记的步骤不会进入本笔清单，
  只能进入下一次导出。
* ``pending``（请求中断后恢复办理等场景）：先登记「受理中」台账但不冻结范围；
  待图恢复、清单取得交付资格时调用 :meth:`finalize` 按当时的有效图解析范围，
  已生效的补登记步骤会连同完整依赖一起纳入。

同一 ``idempotency_key`` 的重试只记一笔，返回同一条台账与同一份 CSV。
"""
from __future__ import annotations

import csv
import hashlib
import io
import threading
import uuid
from datetime import datetime
from typing import Any

from app.services.transform_pipeline import build_graph
from app.store import store

MODULE = "relationship_list"
SOURCE_MODULE = "transform_pipeline"

STATUS_ACCEPTED = "受理中"
STATUS_FROZEN = "已冻结"  # 交付范围已冻结、CSV 可按编号下载

POLICY_FREEZE = "freeze"
POLICY_PENDING = "pending"


class ScopeNotFrozenError(RuntimeError):
    """清单尚未冻结交付范围，不能下载当次 CSV。"""


class RelationshipListService:
    def __init__(self) -> None:
        self._lock = threading.RLock()

    # ── 查询 ──────────────────────────────────────────────────────────────

    def list_records(self) -> list[dict[str, Any]]:
        """按登记顺序返回台账（新发起的在前由路由/前端按需排序）。"""
        return store.rows(MODULE)

    def get_record(self, list_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, list_id)

    def resolve_ref(self, ref: str | int) -> dict[str, Any] | None:
        """按台账数字 id 或清单编号（REL-0001）定位一笔清单。"""
        if isinstance(ref, int) or str(ref).isdigit():
            return self.get_record(int(ref))
        code = str(ref)
        for row in self.list_records():
            if row.get("清单编号") == code:
                return row
        return None

    def _find_by_key(self, key: str) -> dict[str, Any] | None:
        if not key:
            return None
        for row in self.list_records():
            if row.get("idempotency_key") == key:
                return row
        return None

    # ── 发起 / 幂等 ─────────────────────────────────────────────────────

    def issue(
        self,
        *,
        idempotency_key: str | None = None,
        node_ids: list[int] | None = None,
        policy: str = POLICY_FREEZE,
        note: str | None = None,
        operator: str = "值班管理员",
    ) -> tuple[dict[str, Any], bool]:
        """发起一笔关系清单。

        返回 ``(record, created)``；命中同一幂等键时 ``created=False``，
        直接回放原记录（中断重试 / 重复点击都不会多出清单）。
        """
        key = (idempotency_key or "").strip() or f"auto-{uuid.uuid4().hex}"
        with self._lock:
            existing = self._find_by_key(key)
            if existing is not None:
                return existing, False

            rows = store.rows(MODULE)
            list_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            now = datetime.now()
            code = f"REL-{list_id:04d}"
            record: dict[str, Any] = {
                "id": list_id,
                "清单编号": code,
                "导出名称": f"转换流水线关系清单 {code}",
                "来源模块": SOURCE_MODULE,
                "来源": "转换流水线",
                "导出格式": "CSV（节点与依赖关系）",
                "数据范围": "",
                "状态": STATUS_ACCEPTED,
                "status": STATUS_ACCEPTED,
                "scope_policy": policy if policy in (POLICY_FREEZE, POLICY_PENDING) else POLICY_FREEZE,
                "scope_frozen": False,
                "requested_node_ids": [int(n) for n in (node_ids or [])],
                "node_ids": [],
                "node_count": 0,
                "edge_count": 0,
                "范围说明": "",
                "snapshot": None,
                "csv": None,
                "csv_checksum": "",
                "idempotency_key": key,
                "note": note or "",
                "operator": operator,
                "created_at": now.isoformat(timespec="seconds"),
                "创建时间": now.strftime("%Y-%m-%d %H:%M:%S"),
                "frozen_at": None,
                "冻结时间": None,
                "download_count": 0,
                "last_download_at": None,
                "pending": True,
                "abnormal": False,
            }

            if record["scope_policy"] == POLICY_FREEZE:
                self._freeze(record, node_ids)
            rows.append(record)
            return record, True

    def finalize(self, list_id: int) -> dict[str, Any] | None:
        """让一笔「受理中」的清单在图恢复后取得交付资格并冻结范围。"""
        with self._lock:
            record = self.get_record(list_id)
            if record is None:
                return None
            if not record.get("scope_frozen"):
                requested = record.get("requested_node_ids") or None
                self._freeze(record, requested)
            return record

    # ── 范围快照与 CSV ───────────────────────────────────────────────────

    def _freeze(self, record: dict[str, Any], requested_node_ids: list[int] | None) -> None:
        graph = build_graph(store.rows(SOURCE_MODULE))
        all_nodes = graph["nodes"]
        all_edges = graph["edges"]
        id_set = {int(n["id"]) for n in all_nodes}

        if requested_node_ids:
            wanted = [int(n) for n in requested_node_ids if int(n) in id_set]
            # 去重保序；请求里没有覆盖到的节点不擅自扩大范围。
            wanted = list(dict.fromkeys(wanted))
        else:
            wanted = [int(n["id"]) for n in all_nodes]

        adopted = set(wanted)
        # 完整依赖闭包：把所选节点的全部上游依赖一并纳入。
        changed = True
        while changed:
            changed = False
            for edge in all_edges:
                src, dst = int(edge["from"]), int(edge["to"])
                if dst in adopted and src in id_set and src not in adopted:
                    adopted.add(src)
                    changed = True

        nodes = [
            {
                "id": n["id"],
                "步骤序号": n.get("步骤序号", ""),
                "步骤名称": n.get("name", ""),
                "status": n.get("status", ""),
                "输入字段": n.get("输入字段", ""),
                "输出字段": n.get("输出字段", ""),
                "依赖步骤": n.get("依赖步骤", ""),
            }
            for n in all_nodes if int(n["id"]) in adopted
        ]
        edges = [
            {"from": e["from"], "to": e["to"], "label": e.get("label", "依赖"),
             "source": e.get("source", "chain")}
            for e in all_edges
            if int(e["from"]) in adopted and int(e["to"]) in adopted
        ]
        snapshot = {"nodes": nodes, "edges": edges}
        csv_text = render_relationship_csv(record["清单编号"], snapshot, record["创建时间"])

        record["snapshot"] = snapshot
        record["csv"] = csv_text
        record["csv_checksum"] = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()[:16]
        record["node_ids"] = [n["id"] for n in nodes]
        record["node_count"] = len(nodes)
        record["edge_count"] = len(edges)
        record["范围说明"] = f"{len(nodes)} 个转换步骤、{len(edges)} 条依赖关系"
        record["数据范围"] = record["范围说明"]
        now = datetime.now()
        record["frozen_at"] = now.isoformat(timespec="seconds")
        record["冻结时间"] = now.strftime("%Y-%m-%d %H:%M:%S")
        record["status"] = STATUS_FROZEN
        record["状态"] = STATUS_FROZEN
        record["scope_frozen"] = True
        record["pending"] = False

    def csv_for(self, ref: str | int, *, count_download: bool = True) -> tuple[dict[str, Any], str]:
        record = self.resolve_ref(ref)
        if record is None:
            raise KeyError(str(ref))
        if not record.get("scope_frozen") or not record.get("csv"):
            raise ScopeNotFrozenError(
                f"关系清单 {record.get('清单编号')} 仍在受理中，图恢复并冻结交付范围后才能下载 CSV"
            )
        if count_download:
            with self._lock:
                record["download_count"] = int(record.get("download_count", 0)) + 1
                record["last_download_at"] = datetime.now().isoformat(timespec="seconds")
        return record, record["csv"]

    def workbench_view(self, record: dict[str, Any]) -> dict[str, Any]:
        """返回给工作台/流水线页面的台账视图（不含大体积 CSV 与快照全文）。"""
        return {
            key: value
            for key, value in record.items()
            if key not in ("csv", "snapshot")
        }


def render_relationship_csv(code: str, snapshot: dict[str, Any], created_at: str) -> str:
    """渲染关系清单 CSV。

    首行沿用转换流水线旧导出的 ``type,id,name,from,to,label,status`` 表头，
    节点行携带步骤名称与状态，边行携带依赖起止；清单编号体现在下载文件名与
    工作台台账上，保证 CSV 可被标准解析器直接读取并逐行核对节点与依赖。
    """
    del code, created_at  # 编号/时间保存在台账与文件名中，CSV 保持单一表头
    buf = io.StringIO(newline="")
    buf.write("﻿")  # UTF-8 BOM，Excel 打开中文不乱码
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["type", "id", "name", "from", "to", "label", "status"])
    for node in snapshot["nodes"]:
        writer.writerow([
            "node",
            node.get("id", ""),
            node.get("步骤名称") or node.get("步骤序号") or "",
            "", "", "",
            node.get("status", ""),
        ])
    for edge in snapshot["edges"]:
        writer.writerow([
            "edge", "", "",
            edge.get("from", ""),
            edge.get("to", ""),
            edge.get("label", "依赖"),
            "",
        ])
    return buf.getvalue()


relationship_service = RelationshipListService()
