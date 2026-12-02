#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下单事务并发正确性检查（第四阶段，对应 backend/docs/事务边界与并发控制方案.md 第 7 节）。

通过真实 API（POST /orders）并发下单，再直接查库核对，检查五项：
  T1 防超卖：库存 5 件，20 个并发请求各买 1 件 → 应恰好 5 笔 201、15 笔 409，库存归零；
  T2 加锁顺序：40 个并发请求，一半按 [A, B]、一半按 [B, A] 下单 → 应全部 201、无死锁或 5xx；
  T3 幂等（顺序重放）：同一 Idempotency-Key 提交两次 → 同一订单号，只落库一笔；
  T4 幂等（并发重复提交）：同一 Idempotency-Key 并发提交 10 次 → 期望只落库一笔（记录实际值）；
  T5 原子回滚：A 有货、B 缺货的订单 → 409，订单、订单行与 A 的库存均不变。
会修改测试库中 depot 2 的两条库存记录并插入测试订单，只在专用测试库运行。
结果写 benchmark/stage4/order_concurrency_results.json。

用法：
    export DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=root DB_PASSWORD=...
    python3 benchmark/stage4/order_concurrency_check.py --api http://127.0.0.1:8000/api/v1
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

import pymysql

OUT = Path(__file__).resolve().parent / "order_concurrency_results.json"
DEPOT, ITEM_A, ITEM_B, BUYER = 2, 101, 205, 7


def db():
    return pymysql.connect(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3307")),
                           user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""),
                           database=os.getenv("DB_NAME", "depot_sales"), charset="utf8mb4", autocommit=True)


def sql_one(sql, params=()):
    conn = db()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
    conn.close()
    return row


def set_stock(item, qty):
    conn = db()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO stock_levels (depot_id, item_id, qty_on_hand) VALUES (%s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE qty_on_hand = VALUES(qty_on_hand)", (DEPOT, item, qty))
    conn.close()


def stock(item):
    return sql_one("SELECT qty_on_hand FROM stock_levels WHERE depot_id=%s AND item_id=%s", (DEPOT, item))[0]


def counts():
    return {"orders": sql_one("SELECT COUNT(*) FROM sale_orders")[0],
            "lines": sql_one("SELECT COUNT(*) FROM sale_lines")[0]}


def post_order(api, lines, key=None):
    body = json.dumps({"buyer_id": BUYER, "fulfilled_by": DEPOT,
                       "items": [{"item_id": i, "qty": q} for i, q in lines]}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(api + "/orders", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def concurrent(api, payloads):
    results = [None] * len(payloads)
    barrier = threading.Barrier(len(payloads))

    def run(i, lines, key):
        barrier.wait()
        results[i] = post_order(api, lines, key)

    threads = [threading.Thread(target=run, args=(i, lines, key)) for i, (lines, key) in enumerate(payloads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    args = ap.parse_args()
    report = {"measured_at": datetime.now().isoformat(timespec="seconds"), "depot_id": DEPOT,
              "item_a": ITEM_A, "item_b": ITEM_B, "tests": {}}

    set_stock(ITEM_A, 5)
    before = counts()
    res = concurrent(args.api, [([(ITEM_A, 1)], None)] * 20)
    status = Counter(code for code, _ in res)
    after = counts()
    report["tests"]["T1_oversell"] = {
        "setup": "stock(A)=5; 20 concurrent orders x 1 unit", "status_counts": dict(status),
        "orders_inserted": after["orders"] - before["orders"], "final_stock_a": stock(ITEM_A),
        "expected": "201 x5, 409 x15, stock 0",
        "passed": status.get(201) == 5 and status.get(409) == 15 and stock(ITEM_A) == 0
                  and after["orders"] - before["orders"] == 5}

    set_stock(ITEM_A, 100)
    set_stock(ITEM_B, 100)
    before = counts()
    payloads = [([(ITEM_A, 1), (ITEM_B, 1)], None)] * 20 + [([(ITEM_B, 1), (ITEM_A, 1)], None)] * 20
    res = concurrent(args.api, payloads)
    status = Counter(code for code, _ in res)
    after = counts()
    report["tests"]["T2_lock_order"] = {
        "setup": "stock(A)=stock(B)=100; 20 orders [A,B] + 20 orders [B,A], concurrent",
        "status_counts": dict(status), "orders_inserted": after["orders"] - before["orders"],
        "lines_inserted": after["lines"] - before["lines"], "final_stock_a": stock(ITEM_A),
        "final_stock_b": stock(ITEM_B), "expected": "201 x40, stock 60 / 60, no 5xx",
        "passed": status.get(201) == 40 and stock(ITEM_A) == 60 and stock(ITEM_B) == 60}

    key = "stage4-" + uuid.uuid4().hex
    before = counts()
    first = post_order(args.api, [(ITEM_A, 1)], key)
    second = post_order(args.api, [(ITEM_A, 1)], key)
    after = counts()
    report["tests"]["T3_idempotent_replay"] = {
        "setup": "same Idempotency-Key, two sequential requests", "responses": [first, second],
        "orders_inserted": after["orders"] - before["orders"], "expected": "same order_id, 1 order",
        "passed": first[0] == second[0] == 201 and first[1] == second[1]
                  and after["orders"] - before["orders"] == 1}

    key = "stage4-" + uuid.uuid4().hex
    before = counts()
    res = concurrent(args.api, [([(ITEM_A, 1)], key)] * 10)
    after = counts()
    ids = sorted({body["order_id"] for code, body in res if code == 201})
    report["tests"]["T4_idempotent_concurrent"] = {
        "setup": "same Idempotency-Key, 10 concurrent requests",
        "status_counts": dict(Counter(code for code, _ in res)), "distinct_order_ids": len(ids),
        "orders_inserted": after["orders"] - before["orders"], "expected": "1 order",
        "passed": after["orders"] - before["orders"] == 1}

    set_stock(ITEM_A, 100)
    set_stock(ITEM_B, 0)
    before = counts()
    code, body = post_order(args.api, [(ITEM_A, 1), (ITEM_B, 1)])
    after = counts()
    report["tests"]["T5_atomic_rollback"] = {
        "setup": "stock(A)=100, stock(B)=0; one order [A, B]", "response": [code, body],
        "orders_inserted": after["orders"] - before["orders"], "lines_inserted": after["lines"] - before["lines"],
        "final_stock_a": stock(ITEM_A), "expected": "409, nothing inserted, stock(A) still 100",
        "passed": code == 409 and after["orders"] == before["orders"] and after["lines"] == before["lines"]
                  and stock(ITEM_A) == 100}

    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, t in report["tests"].items():
        print(f"{name:26s} {'PASS' if t['passed'] else 'FAIL'}  "
              f"{ {k: v for k, v in t.items() if k not in ('setup', 'expected', 'passed', 'responses', 'response')} }")


if __name__ == "__main__":
    main()
