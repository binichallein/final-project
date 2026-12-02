#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API 层并发吞吐测试（第四阶段）。

bench_api.py 给出的是单连接串行耗时；本脚本用 C 个并发客户端线程在固定时长内持续请求同一接口，
统计实际完成的请求数/秒与延迟分位数，回答「并发下吞吐量能到多少」。
每个线程使用自己的 HTTP keep-alive 连接（与浏览器复用连接的方式一致）；非 2xx 计为错误。

用法：
    python3 benchmark/stage4/load_api.py --api http://127.0.0.1:8000/api/v1 --scale large \
        --workers 1 --out benchmark/stage4/load_test_results.csv
"""
from __future__ import annotations

import argparse
import csv
import http.client
import statistics
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

PLAN = [
    # (查询, 路径, 并发档位, 每档时长秒)
    ("Q4_buyer_history", "/buyers/7/orders", [1, 4, 16, 32], 10),
    ("Q7_recent_state", "/orders/recent", [1, 4, 16, 32], 10),
    ("Q8_depot_recent", "/depots/2/orders/recent", [1, 4, 16, 32], 10),
    ("Q2_depot_sales", "/sales/depot", [1, 4, 16], 10),
    ("Q1_monthly_sales", "/sales/monthly", [1, 4, 16], 15),
]


def worker(host, port, path, deadline, latencies, errors, lock):
    conn = http.client.HTTPConnection(host, port, timeout=60)
    local_lat, local_err = [], 0
    while time.perf_counter() < deadline:
        t0 = time.perf_counter()
        try:
            conn.request("GET", path, headers={"Accept": "application/json"})
            resp = conn.getresponse()
            resp.read()
            if resp.status >= 300:
                local_err += 1
        except Exception:
            local_err += 1
            conn.close()
            conn = http.client.HTTPConnection(host, port, timeout=60)
            continue
        local_lat.append((time.perf_counter() - t0) * 1000)
    conn.close()
    with lock:
        latencies.extend(local_lat)
        errors.append(local_err)


def run_point(base, path, concurrency, duration):
    u = urlparse(base)
    full = u.path.rstrip("/") + path
    latencies, errors, lock = [], [], threading.Lock()
    start = time.perf_counter()
    deadline = start + duration
    threads = [threading.Thread(target=worker, args=(u.hostname, u.port, full, deadline, latencies, errors, lock))
               for _ in range(concurrency)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    elapsed = time.perf_counter() - start
    ordered = sorted(latencies)
    pick = lambda q: ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else float("nan")
    return {"requests": len(latencies), "errors": sum(errors), "elapsed_s": round(elapsed, 2),
            "throughput_rps": round(len(latencies) / elapsed, 1),
            "p50_ms": round(statistics.median(latencies), 2) if latencies else "",
            "p95_ms": round(pick(0.95), 2), "p99_ms": round(pick(0.99), 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    ap.add_argument("--scale", default="large")
    ap.add_argument("--workers", type=int, default=1, help="被测 uvicorn 的进程数，仅记录")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "load_test_results.csv"))
    ap.add_argument("--only", nargs="*", help="只测这些查询，如 Q7_recent_state")
    args = ap.parse_args()
    out = Path(args.out)
    for query, path, levels, duration in PLAN:
        if args.only and query not in args.only:
            continue
        for c in levels:
            res = run_point(args.api, path, c, duration)
            row = {"measured_at": datetime.now().isoformat(timespec="seconds"), "layer": "api",
                   "scale": args.scale, "uvicorn_workers": args.workers, "query": query, "path": path,
                   "concurrency": c, "duration_s": duration, **res}
            new = not out.exists()
            with out.open("a", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(row))
                if new:
                    w.writeheader()
                w.writerow(row)
            print(f"{query:18s} c={c:<3d} {res['throughput_rps']:>8.1f} req/s  p50 {res['p50_ms']:>8} ms  "
                  f"p95 {res['p95_ms']:>8} ms  errors {res['errors']}", flush=True)


if __name__ == "__main__":
    main()
