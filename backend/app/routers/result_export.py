"""结果导出接口：维护导出任务，覆盖发起导出、取消导出等动作。"""
from __future__ import annotations

import csv
import io
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services.relationship_export import ScopeNotFrozenError, relationship_service
from app.services.result_export import ResultExportService

router = APIRouter(prefix="/api/result_export", tags=["结果导出"])

service = ResultExportService()

LIST_FIELDS = ["导出名称", "数据范围", "导出格式", "字段筛选", "批次过滤", "分片大小", "创建时间"]
STATUSES = ["排队中", "导出中", "已完成", "导出失败"]


def query_filters(request: Request) -> dict[str, str]:
    """只接受当前模块声明过的字段，忽略分页等保留参数。"""
    return {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in LIST_FIELDS and value.strip()
    }


@router.get("", response_model=PageResult[dict])
def list_entries(
    request: Request,
    keyword: str | None = Query(default=None, description="按导出名称检索"),
    status: str | None = Query(default=None, description="排队中、导出中、已完成、导出失败"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    """按页面字段、导出名称关键字与状态过滤结果导出列表。"""
    items, total = service.list_entries(
        filters=query_filters(request), keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/export")
def export_entries(
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    """下载当前筛选条件下的 UTF-8 CSV；必须声明在 /{entry_id} 之前。"""
    items, _ = service.list_entries(
        filters=query_filters(request), keyword=keyword, status=status, page=1, size=1000000)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *LIST_FIELDS, "status"])
    for item in items:
        row = []
        for value in [item.get("id"), *(item.get(field, "") for field in LIST_FIELDS), item.get("status", "")]:
            text = "" if value is None else str(value)
            row.append("'" + text if text.startswith(("=", "+", "-", "@")) else text)
        writer.writerow(row)
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="result_export.csv"'})


# ── 转换流水线关系清单工作台：按清单编号下载当次 CSV ──────────────────────

@router.get("/relationship-lists")
def list_relationship_lists() -> dict[str, object]:
    """结果导出工作台中的关系清单台账（与转换流水线页同源同状态）。"""
    records = relationship_service.list_records()
    items = [relationship_service.workbench_view(r) for r in reversed(records)]
    return {"items": items, "total": len(items)}


@router.get("/relationship-lists/{list_ref}")
def get_relationship_list(list_ref: str) -> dict[str, object]:
    """按台账 id 或清单编号（REL-0001）读取一笔关系清单。"""
    record = relationship_service.resolve_ref(list_ref)
    if record is None:
        raise HTTPException(status_code=404, detail=f"关系清单 {list_ref} 不存在")
    return relationship_service.workbench_view(record)


@router.get("/relationship-lists/{list_ref}/csv")
def download_relationship_csv(list_ref: str) -> StreamingResponse:
    """按关系清单编号下载当次办理冻结的 CSV；范围与台账快照逐行一致。"""
    try:
        record, csv_text = relationship_service.csv_for(list_ref)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"关系清单 {list_ref} 不存在")
    except ScopeNotFrozenError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    code = record["清单编号"]
    ascii_name = f"relationship-list-{code}.csv"
    utf8_name = quote(f"关系清单-{code}.csv")
    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{utf8_name}"
            ),
            "X-Relationship-List-Code": code,
            "X-Scope-Node-Count": str(record.get("node_count", 0)),
            "X-Scope-Edge-Count": str(record.get("edge_count", 0)),
            "X-Csv-Checksum": str(record.get("csv_checksum", "")),
        },
    )


@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    """读取单条导出任务明细；不存在时给出可读的错误说明。"""
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"导出任务 {entry_id} 不存在或已归档")
    return entry


@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str, object]) -> ActionResult:
    """登记一条导出任务，缺字段时说明原因而不是静默丢弃。"""
    entry, missing = service.create_entry(payload)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="导出任务已登记", entry=entry)


@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    """对单条导出任务执行发起导出、取消导出；不允许的动作会被拦下并说明原因。"""
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry)
