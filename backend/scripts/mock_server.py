#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""联调替身服务器：仅依赖 Python 标准库。

用途：C 在没有 MySQL/FastAPI 的环境下调通页面字段与交互。
警告：返回的是固定样例数据，禁止用于任何性能数值或报告引用。
启动：python3 mock_server.py --port 8001
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

SAMPLE = {
    "/api/v1/health": {"status": "ok", "stage": "2-mock"},
    "/api/v1/sales/monthly": [
        {"ym": "2026-05", "order_cnt": 4123, "revenue": 1289043.75},
        {"ym": "2026-06", "order_cnt": 4501, "revenue": 1402117.20},
        {"ym": "2026-07", "order_cnt": 4890, "revenue": 1533880.40},
    ],
    "/api/v1/sales/depot": [{"order_cnt": 812, "revenue": 264113.55}],
    "/api/v1/items/top": [
        {"item_id": 1031, "sku": "SKU0001031", "item_name": "Prime Kit 362",
         "units_sold": 814, "revenue": 79612.34},
        {"item_id": 2088, "sku": "SKU0002088", "item_name": "Prime Stand 714",
         "units_sold": 701, "revenue": 62340.10},
    ],
    "/api/v1/buyers/7/orders": [
        {"order_id": 900001, "ordered_at": "2026-11-20T14:15:00", "order_state": "paid"},
        {"order_id": 899982, "ordered_at": "2026-11-12T09:31:00", "order_state": "closed"},
    ],
    "/api/v1/items/search": [
        {"item_id": 1031, "sku": "SKU0001031", "item_name": "Prime Kit 362", "list_price": 97.83},
        {"item_id": 2088, "sku": "SKU0002088", "item_name": "Prime Stand 714", "list_price": 89.90},
    ],
    "/api/v1/audit/staff": [
        {"audit_id": 5001, "signed_in_at": "2026-11-20T08:12:00", "client_ip": "10.19.85.55"},
        {"audit_id": 4998, "signed_in_at": "2026-11-18T17:40:00", "client_ip": "10.24.19.98"},
    ],
    "/api/v1/orders/recent": [
        {"order_id": 900003, "buyer_id": 12, "ordered_at": "2026-11-23T10:02:00"},
        {"order_id": 900002, "buyer_id": 31, "ordered_at": "2026-11-22T21:17:00"},
    ],
    "/api/v1/views/low-stock": [
        {"depot_id": 3, "depot_name": "Aliciaview Depot", "item_id": 221,
         "sku": "SKU0000221", "item_name": "Core Hub 836",
         "qty_on_hand": 4, "reorder_point": 20, "vendor_name": "Hanson-Gomez"},
    ],
    "/api/v1/views/depot-stock-value": [
        {"depot_id": 1, "depot_name": "Wallaceland Depot", "sku_count": 1240,
         "total_units": 98211, "stock_value": 18320445.60},
        {"depot_id": 2, "depot_name": "Schwartzstad Depot", "sku_count": 1188,
         "total_units": 87120, "stock_value": 15980022.15},
    ],
}


def resolve(path: str):
    if path in SAMPLE:
        return SAMPLE[path]
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 4 and parts[:3] == ["api", "v1", "depots"] and parts[-1] == "recent":
        return [{"order_id": 900003, "ordered_at": "2026-11-23T10:02:00", "order_state": "placed"}]
    if len(parts) == 5 and parts[:3] == ["api", "v1", "buyers"] and parts[4] == "orders":
        return SAMPLE["/api/v1/buyers/7/orders"]
    if len(parts) == 3 and parts[:2] == ["api", "v1"] and parts[2].startswith("explain"):
        return {"query": parts[2], "plan": [
            {"id": 1, "select_type": "SIMPLE", "table": "o", "type": "range",
             "key": "ix_orders_state_time", "rows": 1194, "Extra": "Using index condition"}]}
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):  # noqa: N802
        self._send(200, {})

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        # 消费查询参数，保证与真实接口同样的 URL 可调用
        parse_qs(parsed.query)
        payload = resolve(parsed.path)
        if payload is None:
            self._send(404, {"detail": "not found in mock"})
            return
        self._send(200, payload)

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path != "/api/v1/orders":
            self._send(404, {"detail": "not found in mock"})
            return
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self._send(201, {"order_id": 900004, "buyer_id": 7, "fulfilled_by": 2, "lines": 1,
                         "_mock": True})

    def log_message(self, fmt: str, *args) -> None:
        super().log_message(fmt, *args)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"mock server on http://127.0.0.1:{args.port}/api/v1/health")
    server.serve_forever()


if __name__ == "__main__":
    main()
