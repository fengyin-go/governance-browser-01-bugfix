"""质量审计接口：审计规则触发后自动生成异常处理记录。"""
from __future__ import annotations

import csv
import io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.quality_audit import QualityAuditService
from app.pipeline import audit_trigger_error

router = APIRouter(prefix="/api/quality_audit", tags=["质量审计"])
service = QualityAuditService()
LIST_FIELDS = ["规则名称", "绑定任务", "校验维度", "阈值条件", "采样比例", "违规动作", "告警渠道"]
STATUSES = ["草稿", "已启用", "已暂停", "已废弃"]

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
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="quality_audit.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"审计规则 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str, object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="审计规则已创建", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    if payload.action.strip() == "启用规则" and entry.get("status") == "已启用":
        audit_trigger_error(entry)
    return ActionResult(ok=True, message=message, entry=entry)
