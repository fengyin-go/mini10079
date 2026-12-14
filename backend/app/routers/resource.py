"""统一资源接口：查询、导出、登记、动作、关联单据和操作回执按模块 key 分派到领域服务。

路由层不做业务判断：状态机、跨模块准入和回滚都在领域服务里，
这里只负责把请求参数交给服务，并把业务拒绝翻译成一句可读的失败回执。
"""

from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import (
    ActionPayload,
    ActionResult,
    EntryPayload,
    PageResult,
    ReceiptResult,
    RelatedResult,
)
from app.services import service_for
from app.store import ConflictError

router = APIRouter(prefix="/api", tags=["业务资源"])


def require_service(module: str):
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return service


def _filters(request: Request, service) -> dict[str, str]:
    return {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service(module)
    items, total = service.list_entries(
        filters=_filters(request, service), keyword=keyword, status=status,
        page=page, size=size,
    )
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    items, _ = service.list_entries(
        filters=_filters(request, service), keyword=keyword, status=status,
        page=1, size=1_000_000,
    )
    columns = [*service.LIST_FIELDS, *service.DETAIL_FIELDS, "status", "version"]
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *columns])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in columns)]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.get("/{module}/{entry_id}/related", response_model=list[RelatedResult])
def related_entries(module: str, entry_id: int) -> list[dict[str, Any]]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return service.related(entry)


@router.get("/{module}/{entry_id}/receipts", response_model=list[ReceiptResult])
def entry_receipts(module: str, entry_id: int) -> list[dict[str, Any]]:
    service = require_service(module)
    if service.get_entry(entry_id) is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return service.receipts(entry_id)


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    values = dict(payload.values)
    if payload.remark and "备注" in service.LIST_FIELDS and not str(values.get("备注") or "").strip():
        values["备注"] = payload.remark
    try:
        entry, message = service.create_entry(
            values, operator=payload.operator.strip(), request_key=payload.request_key.strip())
    except ConflictError as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(
        ok=entry is not None, message=message, entry=entry,
        version=int(entry.get("version", 1)) if entry else None,
    )


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    values = dict(payload.values)
    if payload.remark and "备注" in service.LIST_FIELDS:
        values["备注"] = payload.remark
    try:
        entry, message = service.run_action(
            entry_id, payload.action.strip(),
            operator=payload.operator.strip(),
            expected_version=payload.expected_version,
            request_key=payload.request_key.strip(),
            values=values,
        )
    except ConflictError as exc:
        return ActionResult(ok=False, message=str(exc))
    return ActionResult(
        ok=entry is not None, message=message, entry=entry,
        version=int(entry.get("version", 1)) if entry else None,
    )
