# -*- coding: utf-8 -*-
"""
索引前后查询性能基准（Track 1 / 任务A）

对 03_sample_queries.sql 中 Q1-Q8 在固定参数下计时:
    --phase baseline  仅建表脚本自带索引
    --phase indexed   已执行 02_indexes.sql
每查询预热 1 次后连续执行 5 次取中位数, 同时保存 EXPLAIN。

用法:
    python bench_index.py --scale small --phase baseline
结果追加写入 benchmark/results.csv, EXPLAIN 存 benchmark/explain/
"""
import argparse
import csv
import statistics
import time
from pathlib import Path

import pymysql

QUERIES = {
    "Q1_monthly_sales": (
        """SELECT DATE_FORMAT(o.ordered_at, '%%Y-%%m') AS ym,
                  COUNT(DISTINCT o.order_id) AS order_cnt,
                  SUM(l.line_total) AS revenue
           FROM sale_orders o
           JOIN sale_lines l ON l.order_id = o.order_id
           WHERE o.order_state IN ('paid','shipped','closed')
             AND o.ordered_at >= %s
           GROUP BY ym ORDER BY ym""",
        ("2026-05-01 00:00:00",),
        "ix_orders_state_time",
    ),
    "Q2_depot_sales": (
        """SELECT COUNT(DISTINCT o.order_id) AS order_cnt,
                  SUM(l.line_total) AS revenue
           FROM sale_orders o
           JOIN sale_lines l ON l.order_id = o.order_id
           WHERE o.fulfilled_by = %s
             AND o.ordered_at >= %s
             AND o.order_state IN ('paid','shipped','closed')""",
        (2, "2026-05-01 00:00:00"),
        "ix_orders_depot_time",
    ),
    "Q3_top_items": (
        """SELECT i.item_id, i.sku, i.item_name,
                  SUM(l.qty) AS units_sold, SUM(l.line_total) AS revenue
           FROM sale_lines l
           JOIN items i ON i.item_id = l.item_id
           GROUP BY i.item_id, i.sku, i.item_name
           ORDER BY revenue DESC LIMIT 10""",
        (),
        "ix_lines_item_cover",
    ),
    "Q4_buyer_history": (
        """SELECT o.order_id, o.ordered_at, o.order_state
           FROM sale_orders o
           WHERE o.buyer_id = %s
           ORDER BY o.ordered_at DESC LIMIT 20""",
        (7,),
        "ix_orders_buyer_time",
    ),
    "Q5_name_prefix": (
        """SELECT item_id, sku, item_name, list_price
           FROM items WHERE item_name LIKE %s LIMIT 50""",
        ("Prime A%",),
        "ix_items_name",
    ),
    "Q7_recent_state": (
        """SELECT o.order_id, o.buyer_id, o.ordered_at
           FROM sale_orders o
           WHERE o.order_state = %s AND o.ordered_at >= %s
           ORDER BY o.ordered_at DESC LIMIT 50""",
        ("placed", "2026-11-19 00:00:00"),
        "ix_orders_state_time",
    ),
    "Q8_depot_recent": (
        """SELECT o.order_id, o.ordered_at, o.order_state
           FROM sale_orders o
           WHERE o.fulfilled_by = %s AND o.ordered_at >= %s
           ORDER BY o.ordered_at DESC LIMIT 50""",
        (2, "2026-11-19 00:00:00"),
        "ix_orders_depot_time",
    ),
    "Q6_staff_audit": (
        """SELECT audit_id, signed_in_at, client_ip
           FROM session_audit
           WHERE staff_id = %s AND signed_in_at >= %s
           ORDER BY signed_in_at DESC LIMIT 50""",
        (3, "2026-10-01 00:00:00"),
        "ix_audit_staff_time",
    ),
}

RUNS = 5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", required=True)
    ap.add_argument("--phase", choices=["baseline", "indexed"], required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3307)
    args = ap.parse_args()

    base = Path(__file__).resolve().parent.parent / "benchmark"
    (base / "explain").mkdir(parents=True, exist_ok=True)
    conn = pymysql.connect(host=args.host, port=args.port, user="root",
                           database="depot_sales", charset="utf8mb4")
    rows = []
    try:
        with conn.cursor() as cur:
            # 批量装载后统计信息可能过期, 先刷新保证计划选择公平
            cur.execute("ANALYZE TABLE sale_orders, sale_lines, items, "
                        "session_audit, stock_levels")
            cur.fetchall()
            for qid, (sql, params, index_name) in QUERIES.items():
                cur.execute(sql, params)          # 预热
                cur.fetchall()
                timings = []
                for _ in range(RUNS):
                    t0 = time.perf_counter()
                    cur.execute(sql, params)
                    cur.fetchall()
                    timings.append((time.perf_counter() - t0) * 1000)
                median_ms = statistics.median(timings)

                cur.execute("EXPLAIN " + sql, params)
                plan = cur.fetchall()
                plan_file = base / "explain" / f"{args.scale}_{args.phase}_{qid}.txt"
                plan_file.write_text(
                    "\n".join("\t".join(str(c) for c in r) for r in plan),
                    encoding="utf-8")
                rows.append(dict(scale=args.scale, phase=args.phase,
                                 query=qid, index_name=index_name,
                                 median_ms=round(median_ms, 2),
                                 min_ms=round(min(timings), 2),
                                 max_ms=round(max(timings), 2)))
                print(f"{args.scale:6s} {args.phase:8s} {qid:18s} "
                      f"{median_ms:10.2f} ms")
    finally:
        conn.close()

    csv_path = base / "results.csv"
    new_file = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
