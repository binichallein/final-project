#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API 层性能测试脚本（B 的职责）。

测量：单接口预热 1 次后连续 N 次，输出中位数、p95、单连接串行吞吐上限。
用法：
    python3 bench_api.py --url http://127.0.0.1:8000/api/v1/sales/monthly \
        --scale medium --out ../benchmark/api_latency_results.csv

注意：
- 本脚本不生成假数据；未连接真实服务时不会产出结果文件。
- 与数据库层基准 benchmark/results.csv 分开存放，报告中必须标明层级。
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
import urllib.request
from datetime import datetime
from pathlib import Path

FIELDS = ["measured_at", "layer", "scale", "url", "runs",
          "median_ms", "p95_ms", "min_ms", "max_ms", "throughput_qps", "http_status"]


def once(url: str) -> tuple[float, int]:
    start = time.perf_counter()
    with urllib.request.urlopen(url, timeout=30) as resp:
        body = resp.read()
        status = resp.status
    json.loads(body.decode("utf-8"))  # 确认响应是合法 JSON，避免只测到错误页
    return (time.perf_counter() - start) * 1000, status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--scale", required=True, choices=["small", "medium", "large"])
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--out", default="../benchmark/api_latency_results.csv")
    args = ap.parse_args()

    once(args.url)  # 预热，结果不计入
    samples, statuses = [], []
    for _ in range(args.runs):
        ms, status = once(args.url)
        samples.append(ms)
        statuses.append(status)

    ordered = sorted(samples)
    median = statistics.median(samples)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    row = {
        "measured_at": datetime.now().isoformat(timespec="seconds"),
        "layer": "api",
        "scale": args.scale,
        "url": args.url,
        "runs": args.runs,
        "median_ms": f"{median:.2f}",
        "p95_ms": f"{p95:.2f}",
        "min_ms": f"{min(samples):.2f}",
        "max_ms": f"{max(samples):.2f}",
        "throughput_qps": f"{1000 / median:.2f}" if median else "",
        "http_status": statuses[-1],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_header = not out.exists()
    with out.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if write_header:
            w.writeheader()
        w.writerow(row)
    print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
