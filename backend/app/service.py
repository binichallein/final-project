"""服务层：只读查询 + 事务性写入。

所有业务规则在这一层实现，API 层只做参数校验和响应包装。
"""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Tuple

from . import queries as Q
from .db import jsonable, read_conn, write_tx


class InsufficientStock(Exception):
    pass


class InvalidOrder(Exception):
    pass


# 幂等键存储：第二步用内存实现，部署时替换为 Redis（见 docs/事务边界与并发控制方案.md）
_IDEMPOTENCY: Dict[str, Dict[str, Any]] = {}
_IDEMPOTENCY_LOCK = threading.Lock()

EXPLAIN_TARGETS = {
    "Q1_monthly_sales": (Q.Q1_MONTHLY_SALES, ("2026-05-01 00:00:00",)),
    "Q2_depot_sales": (Q.Q2_DEPOT_SALES, (2, "2026-05-01 00:00:00")),
    "Q3_top_items": (Q.Q3_TOP_ITEMS, ()),
    "Q4_buyer_history": (Q.Q4_BUYER_HISTORY, (7,)),
    "Q5_name_prefix": (Q.Q5_NAME_PREFIX, ("Prime A%",)),
    "Q6_staff_audit": (Q.Q6_STAFF_AUDIT, (3, "2026-10-01 00:00:00")),
    "Q7_recent_state": (Q.Q7_RECENT_STATE, ("placed", "2026-11-19 00:00:00")),
    "Q8_depot_recent": (Q.Q8_DEPOT_RECENT, (2, "2026-11-19 00:00:00")),
}


def _fetch_all(sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
    with read_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return [jsonable(row) for row in cur.fetchall()]


def monthly_sales(start_date: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q1_MONTHLY_SALES, (start_date,))


def depot_sales(depot_id: int, start_date: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q2_DEPOT_SALES, (depot_id, start_date))


def top_items() -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q3_TOP_ITEMS)


def buyer_history(buyer_id: int) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q4_BUYER_HISTORY, (buyer_id,))


def name_prefix(prefix: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q5_NAME_PREFIX, (prefix,))


def staff_audit(staff_id: int, start_date: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q6_STAFF_AUDIT, (staff_id, start_date))


def recent_state(state: str, start_date: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q7_RECENT_STATE, (state, start_date))


def depot_recent(depot_id: int, start_date: str) -> List[Dict[str, Any]]:
    return _fetch_all(Q.Q8_DEPOT_RECENT, (depot_id, start_date))


def low_stock() -> List[Dict[str, Any]]:
    return _fetch_all(Q.V1_LOW_STOCK)


def depot_stock_value() -> List[Dict[str, Any]]:
    return _fetch_all(Q.V2_DEPOT_STOCK_VALUE)


def explain(query_id: str) -> Dict[str, Any]:
    """给 B 的基准脚本使用：返回固定参数下的执行计划。"""
    if query_id not in EXPLAIN_TARGETS:
        raise InvalidOrder(f"unknown query id: {query_id}")
    sql, params = EXPLAIN_TARGETS[query_id]
    rows = _fetch_all("EXPLAIN " + sql, params)
    return {"query": query_id, "plan": rows}


def create_order(
    buyer_id: int,
    fulfilled_by: int,
    items: List[Dict[str, int]],
    idempotency_key: str | None = None,
) -> Dict[str, Any]:
    """下单：在一个事务内完成库存锁定、价格快照、订单与订单行落库。

    并发控制：
    1. 对所有 item_id 排序后逐行 SELECT ... FOR UPDATE，保证多订单并发时加锁顺序一致，
       避免交叉加锁造成死锁；
    2. 扣减在同一事务内完成，依赖行锁防止超卖；
    3. 唯一键 (order_id, item_id) 防止同一订单重复挂同一商品。
    """
    if not items:
        raise InvalidOrder("items must not be empty")
    normalized: Dict[int, int] = {}
    for row in items:
        item_id, qty = int(row["item_id"]), int(row["qty"])
        if qty <= 0:
            raise InvalidOrder("qty must be positive")
        normalized[item_id] = normalized.get(item_id, 0) + qty

    if idempotency_key:
        with _IDEMPOTENCY_LOCK:
            if idempotency_key in _IDEMPOTENCY:
                return dict(_IDEMPOTENCY[idempotency_key])

    with write_tx() as conn:
        with conn.cursor() as cur:
            prices: Dict[int, Any] = {}
            for item_id in sorted(normalized):
                cur.execute(Q.SQL_LOCK_STOCK, (fulfilled_by, item_id))
                stock = cur.fetchone()
                if stock is None:
                    raise InsufficientStock(f"no stock row for item {item_id} in depot {fulfilled_by}")
                if stock["qty_on_hand"] < normalized[item_id]:
                    raise InsufficientStock(f"item {item_id} insufficient: {stock['qty_on_hand']}")
                cur.execute(Q.SQL_READ_LIST_PRICE, (item_id,))
                price_row = cur.fetchone()
                if price_row is None:
                    raise InvalidOrder(f"unknown item {item_id}")
                prices[item_id] = price_row["list_price"]

            cur.execute(Q.SQL_INSERT_ORDER, (buyer_id, fulfilled_by))
            order_id = cur.lastrowid

            for item_id in sorted(normalized):
                qty = normalized[item_id]
                cur.execute(Q.SQL_INSERT_LINE, (order_id, item_id, qty, prices[item_id]))
                cur.execute(Q.SQL_DEDUCT_STOCK, (qty, fulfilled_by, item_id))

    result = {"order_id": order_id, "buyer_id": buyer_id,
              "fulfilled_by": fulfilled_by, "lines": len(normalized)}
    if idempotency_key:
        with _IDEMPOTENCY_LOCK:
            _IDEMPOTENCY[idempotency_key] = dict(result)
    return result
