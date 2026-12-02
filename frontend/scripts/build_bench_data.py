#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 benchmark/derived_latency_throughput.csv 原样转成前端可直接加载的 js/bench_data.js。

前端「索引前后对比」页面只读这一个文件，数值不经任何改写，
保证页面上的每个数都能回溯到 B 的派生表（再回溯到 A 的 results.csv）。
页面以 file:// 打开时浏览器禁止 fetch 本地 CSV，所以转成 JS 全局变量。

用法：python3 frontend/scripts/build_bench_data.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "benchmark" / "derived_latency_throughput.csv"
OUT = ROOT / "frontend" / "js" / "bench_data.js"

NUM_FIELDS = ("baseline_median_ms", "indexed_median_ms", "speedup_x", "baseline_qps", "indexed_qps")


def main() -> None:
    rows = []
    with SRC.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append({
                "scale": r["scale"],
                "scale_label": r["scale_label"],
                "query": r["query"],
                **{k: float(r[k]) for k in NUM_FIELDS},
            })
    payload = json.dumps(rows, ensure_ascii=False, indent=1)
    OUT.write_text(
        "// 自动生成，请勿手改。来源：benchmark/derived_latency_throughput.csv\n"
        "// 重新生成：python3 frontend/scripts/build_bench_data.py\n"
        f"window.BENCH_SOURCE = 'benchmark/derived_latency_throughput.csv';\n"
        f"window.BENCH_DATA = {payload};\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT.relative_to(ROOT)} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
