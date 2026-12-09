"""转换流水线 DAG 拓扑接口：返回节点、连线图结构，并发起关系清单。

关系清单的台账与 CSV 由 ``app.services.relationship_export`` 统一管理，
转换流水线与结果导出两个路由共用同一份服务单例，保证编号、状态一致。
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, RelationshipIssuePayload
from app.services.relationship_export import relationship_service
from app.services.transform_pipeline import TransformPipelineService

router = APIRouter(prefix="/api/transform_pipeline", tags=["转换流水线"])

service = TransformPipelineService()
LIST_FIELDS = ["步骤序号", "步骤名称", "输入字段", "转换逻辑", "输出字段", "依赖步骤", "失败策略"]
STATUSES = ["草稿", "已测试", "已生效", "已废弃"]


def _safe_cell(value: Any) -> str:
    """防 CSV 公式注入：危险起始字符前加单引号（与结果导出导出口径一致）。"""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@")):
        text = "'" + text
    return text


@router.get("")
def get_graph() -> dict[str, Any]:
    """返回节点与边组成的 DAG 图数据。"""
    return service.get_graph()


@router.get("/export")
def export_entries() -> StreamingResponse:
    """旧版直接导出节点/边 CSV（保留原入口）；新办理流程请走关系清单。"""
    nodes, edges = service.raw_data()
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["type", "id", "name", "from", "to", "label", "status"])
    for node in nodes:
        writer.writerow([
            "node", node.get("id", ""), _safe_cell(node.get("name", "")),
            "", "", "", node.get("status", ""),
        ])
    for edge in edges:
        writer.writerow([
            "edge", "", "", edge.get("from", ""), edge.get("to", ""),
            edge.get("label", "依赖"), "",
        ])
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="transform_pipeline.csv"'})


# ── 关系清单：转换流水线发起，写入结果导出工作台 ──────────────────────────

@router.post("/relationship-lists", response_model=ActionResult)
def issue_relationship_list(payload: RelationshipIssuePayload, request: Request) -> ActionResult:
    """发起一笔关系清单；同一 idempotency_key 的中断重试只登记一次。

    幂等键可放在请求体，也可通过 ``Idempotency-Key`` / ``X-Idempotency-Key``
    请求头传递，便于不同客户端的中断重试复用同一笔办理。
    """
    idem_key = (
        payload.idempotency_key
        or request.headers.get("idempotency-key")
        or request.headers.get("x-idempotency-key")
    )
    record, created = relationship_service.issue(
        idempotency_key=idem_key,
        node_ids=payload.node_ids,
        policy=payload.policy or "freeze",
        note=payload.note,
    )
    view = relationship_service.workbench_view(record)
    code = record["清单编号"]
    if not created:
        message = f"关系清单 {code} 已存在，中断重试同一笔未重复登记（状态：{record['status']}）"
    elif record["status"] == "受理中":
        message = f"关系清单 {code} 已受理，待图恢复冻结交付范围后可在结果导出按编号下载"
    else:
        message = f"关系清单 {code} 已写入结果导出工作台（状态：{record['status']}，{record['范围说明']}）"
    return ActionResult(ok=True, message=message, entry=view)


@router.get("/relationship-lists")
def list_relationship_lists() -> dict[str, Any]:
    """转换流水线页的关系清单台账，与结果导出工作台读取同一数据。"""
    records = relationship_service.list_records()
    items = [relationship_service.workbench_view(r) for r in reversed(records)]
    return {"items": items, "total": len(items)}


@router.post("/relationship-lists/{list_id}/finalize", response_model=ActionResult)
def finalize_relationship_list(list_id: int) -> ActionResult:
    """图恢复后为受理中的清单冻结交付范围（补登记的已生效步骤随之纳入）。"""
    record = relationship_service.finalize(list_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"关系清单 {list_id} 不存在")
    return ActionResult(
        ok=True,
        message=f"关系清单 {record['清单编号']} 已取得交付资格并冻结范围（{record['范围说明']}）",
        entry=relationship_service.workbench_view(record),
    )


@router.get("/{entry_id}")
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"转换步骤 {entry_id} 不存在")
    return entry


@router.post("")
def create_entry(payload: EntryPayload) -> ActionResult:
    entry_or_none, missing = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="转换步骤已登记", entry=entry_or_none)


@router.post("/{entry_id}/actions")
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry_or_none, message = service.run_action(entry_id, payload.action.strip())
    if entry_or_none is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry_or_none)
