"""API 层：只做参数校验、路由与响应包装，不含业务逻辑。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from . import service

router = APIRouter(prefix="/api/v1", tags=["depot-sales"])


class OrderLine(BaseModel):
    item_id: int = Field(gt=0)
    qty: int = Field(gt=0)


class CreateOrderRequest(BaseModel):
    buyer_id: int = Field(gt=0)
    fulfilled_by: int = Field(gt=0)
    items: List[OrderLine]


@router.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "stage": "2-backend-skeleton"}


@router.get("/sales/monthly")
def api_monthly_sales(
    start_date: str = Query("2026-05-01 00:00:00", description="起始时间，含"),
) -> List[Dict[str, Any]]:
    return service.monthly_sales(start_date)


@router.get("/sales/depot")
def api_depot_sales(
    depot_id: int = Query(2, gt=0),
    start_date: str = Query("2026-05-01 00:00:00"),
) -> List[Dict[str, Any]]:
    return service.depot_sales(depot_id, start_date)


@router.get("/items/top")
def api_top_items() -> List[Dict[str, Any]]:
    return service.top_items()


@router.get("/buyers/{buyer_id}/orders")
def api_buyer_history(buyer_id: int) -> List[Dict[str, Any]]:
    return service.buyer_history(buyer_id)


@router.get("/items/search")
def api_name_prefix(
    prefix: str = Query("Prime A%", description="LIKE 前缀，如 Prime A%"),
) -> List[Dict[str, Any]]:
    return service.name_prefix(prefix)


@router.get("/audit/staff")
def api_staff_audit(
    staff_id: int = Query(3, gt=0),
    start_date: str = Query("2026-10-01 00:00:00"),
) -> List[Dict[str, Any]]:
    return service.staff_audit(staff_id, start_date)


@router.get("/orders/recent")
def api_recent_state(
    state: str = Query("placed"),
    start_date: str = Query("2026-11-19 00:00:00"),
) -> List[Dict[str, Any]]:
    return service.recent_state(state, start_date)


@router.get("/depots/{depot_id}/orders/recent")
def api_depot_recent(
    depot_id: int,
    start_date: str = Query("2026-11-19 00:00:00"),
) -> List[Dict[str, Any]]:
    return service.depot_recent(depot_id, start_date)


@router.get("/views/low-stock")
def api_low_stock() -> List[Dict[str, Any]]:
    return service.low_stock()


@router.get("/views/depot-stock-value")
def api_depot_stock_value() -> List[Dict[str, Any]]:
    return service.depot_stock_value()


@router.get("/explain/{query_id}")
def api_explain(query_id: str) -> Dict[str, Any]:
    return service.explain(query_id)


@router.post("/orders", status_code=201)
def api_create_order(
    payload: CreateOrderRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
) -> Dict[str, Any]:
    try:
        return service.create_order(
            payload.buyer_id,
            payload.fulfilled_by,
            [line.model_dump() for line in payload.items],
            idempotency_key,
        )
    except service.InsufficientStock as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except service.InvalidOrder as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
