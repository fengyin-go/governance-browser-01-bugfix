"""限速守护接口：根据监控健康评分自动熔断/恢复。"""
from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.rate_guard import RateGuardService
from app.pipeline import rate_guard_circuit_breaker
from app.store import store

router = APIRouter(prefix="/api/rate_guard", tags=["限速守护"])
service = RateGuardService()
LIST_FIELDS = ["规则名称", "绑定任务", "每秒上限", "突发容量", "冷却时长", "熔断阈值", "降级策略"]
STATUSES = ["草稿", "已生效", "已熔断", "已关闭"]

def query_filters(request: Request) -> dict[str, str]:
    return {k: v.strip() for k, v in request.query_params.items() if k in LIST_FIELDS and v.strip()}

@router.get("", response_model=PageResult[dict])
def list_entries(request: Request, keyword: str|None=Query(default=None), status: str|None=Query(default=None), page: int=Query(default=1,ge=1), size: int=Query(default=20,ge=1,le=200)) -> PageResult[dict]:
    items, total = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)

@router.get("/export")
def export_entries(request: Request, keyword: str|None=Query(default=None), status: str|None=Query(default=None)) -> StreamingResponse:
    items, _ = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=1, size=1000000)
    output = io.StringIO(); output.write("\ufeff")
    w = csv.writer(output, lineterminator="\n"); w.writerow(["id",*LIST_FIELDS,"status"])
    for item in items:
        r = [item.get("id"),*(item.get(f,"") for f in LIST_FIELDS),item.get("status","")]
        w.writerow(["'"+str(x) if str(x).startswith(("=","+","-","@")) else str(x) for x in r])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition":'attachment; filename="rate_guard.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"限速规则 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str,object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="限速规则已创建", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry)

@router.post("/check-circuit", response_model=ActionResult)
def check_circuit() -> ActionResult:
    """检查所有已生效限速规则并根据监控健康评分触发熔断/恢复"""
    results = []
    for rule in store.rows("rate_guard"):
        if rule.get("status") == "已生效":
            r = rate_guard_circuit_breaker(rule)
            results.append(r)
    return ActionResult(ok=True, message=f"检查完成，处理 {len(results)} 条规则", entry={"results": results})