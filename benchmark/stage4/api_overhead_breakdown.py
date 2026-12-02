#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API 固定开销拆解（第四阶段）。

轻量查询在数据库层只需零点几毫秒，经 API 后约 6 ms。本脚本在同一台机器上分别计时：
  1. GET /health：HTTP 往返 + FastAPI 路由与 JSON，不访问数据库；
  2. pymysql 建连 + 关闭：后端 db.read_conn() 每个请求都会新建一次连接；
  3. 建连后执行一条轻量查询（Q7，与 run_stage4.py 相同参数）再关闭：近似后端处理一次 Q7 的数据库部分。
每项预热 1 次后计时 N 次，取中位数与 p95，写入 benchmark/stage4/api_overhead_breakdown.csv。

用法：
    export DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=root DB_PASSWORD=...
    python3 benchmark/stage4/api_overhead_breakdown.py --api http://127.0.0.1:8000/api/v1 --runs 200
"""
from __future__ import annotations

import argparse
import csv
import os
import statistics
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import pymysql

OUT = Path(__file__).resolve().parent / "api_overhead_breakdown.csv"
Q7 = ("SELECT o.order_id, o.buyer_id, o.ordered_at FROM sale_orders o "
      "WHERE o.order_state = %s AND o.ordered_at >= %s ORDER BY o.ordered_at DESC LIMIT 50")
Q7_PARAMS = ("placed", "2026-11-19 00:00:00")


def db_kwargs() -> dict:
    return dict(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3307")),
                user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""),
                database=os.getenv("DB_NAME", "depot_sales"), charset="utf8mb4")


def timed(fn, runs: int) -> list:
    fn()
    out = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t0) * 1000)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--scale", default="large")
    args = ap.parse_args()
    kw = db_kwargs()

    def health():
        with urllib.request.urlopen(args.api + "/health", timeout=10) as r:
            r.read()

    def connect_close():
        pymysql.connect(**kw).close()

    def connect_q7_close():
        conn = pymysql.connect(**kw)
        with conn.cursor() as cur:
            cur.execute(Q7, Q7_PARAMS)
            cur.fetchall()
        conn.rollback()
        conn.close()

    conn = pymysql.connect(**kw)
    cur = conn.cursor()

    def q7_reused_connection():
        cur.execute(Q7, Q7_PARAMS)
        cur.fetchall()

    def api_q7():
        with urllib.request.urlopen(args.api + "/orders/recent", timeout=10) as r:
            r.read()

    items = [("GET /health（不访问数据库）", health), ("pymysql 建连 + 关闭", connect_close),
             ("建连 + Q7 + 回滚关闭", connect_q7_close), ("Q7，复用已有连接", q7_reused_connection),
             ("GET /orders/recent（Q7 完整 API）", api_q7)]
    rows = []
    for label, fn in items:
        samples = timed(fn, args.runs)
        ordered = sorted(samples)
        rows.append({"measured_at": datetime.now().isoformat(timespec="seconds"), "scale": args.scale,
                     "component": label, "runs": args.runs,
                     "median_ms": f"{statistics.median(samples):.2f}",
                     "p95_ms": f"{ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]:.2f}"})
        print(f"{label:34s} median {rows[-1]['median_ms']:>8s} ms   p95 {rows[-1]['p95_ms']:>8s} ms")
    conn.close()
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
