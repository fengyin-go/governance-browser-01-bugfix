"""去重引擎接口：启用策略后执行去重并生成导出数据集。"""
from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.dedup_engine import DedupEngineService
from app.pipeline import run_dedup_and_prepare_export

router = APIRouter(prefix="/api/dedup_engine", tags=["去重引擎"])
service = DedupEngineService()
LIST_FIELDS = ["策略名称", "唯一键组合", "时间窗口", "去重粒度", "冲突解决", "保留策略", "索引字段"]
STATUSES = ["草稿", "已生效", "已暂停", "已废弃"]

def query_filters(request: Request) -> dict[str, str]:
    return {k: v.strip() for k, v in request.query_params.items() if k in LIST_FIELDS and v.strip()}

@router.get("", response_model=PageResult[dict])
def list_entries(request: Request, keyword: str | None = Query(default=None), status: str | None = Query(default=None), page: int = Query(default=1, ge=1), size: int = Query(default=20, ge=1, le=200)) -> PageResult[dict]:
    items, total = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)

@router.get("/export")
def export_entries(request: Request, keyword: str | None = Query(default=None), status: str | None = Query(default=None)) -> StreamingResponse:
    items, _ = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=1, size=1000000)
    output = io.StringIO(); output.write("\ufeff")
    w = csv.writer(output, lineterminator="\n"); w.writerow(["id", *LIST_FIELDS, "status"])
    for item in items:
        r = [item.get("id"), *(item.get(f, "") for f in LIST_FIELDS), item.get("status", "")]
        w.writerow(["'" + str(x) if str(x).startswith(("=", "+", "-", "@")) else str(x) for x in r])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="dedup_engine.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"去重策略 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str, object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="去重策略已创建", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    if payload.action.strip() == "启用策略" and entry.get("status") == "已生效":
        dedup_result = run_dedup_and_prepare_export(entry)
        return ActionResult(ok=True, message=f"去重完成: {dedup_result.get('total_before', 0)} -> {dedup_result.get('total_after', 0)}", entry=entry)
    return ActionResult(ok=True, message=message, entry=entry)

@router.get("/api/collect", response_model=dict)
def read_collection_metrics() -> dict:
    """读取去重统计数据供结果导出消费"""
    from app.pipeline import _read_json
    data = _read_json("dedup_collection.json") or {"total": 0, "deduped": 0}
    return {"ok": True, "data": data}
