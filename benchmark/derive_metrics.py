#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 A 的实测 results.csv 派生吞吐量、响应延迟与规模曲线。

纯标准库实现，不依赖 matplotlib/pandas。
所有数值 100% 来自 ../benchmark/results.csv，公式在输出文件与报告中写明。

用法：python3 benchmark/derive_metrics.py
输出：
  benchmark/derived_latency_throughput.csv
  benchmark/scale_curves.svg
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
SRC = BASE / "results.csv"
OUT_CSV = BASE / "derived_latency_throughput.csv"
OUT_SVG = BASE / "scale_curves.svg"

SCALES = ["small", "medium", "large"]
SCALE_LABEL = {"small": "1万行", "medium": "10万行", "large": "100万行"}
CURVE_QUERIES = ["Q1_monthly_sales", "Q3_top_items", "Q7_recent_state", "Q8_depot_recent"]
COLORS = {"Q1_monthly_sales": "#2563eb", "Q3_top_items": "#dc2626",
          "Q7_recent_state": "#059669", "Q8_depot_recent": "#7c3aed"}


def load() -> dict:
    data = {}
    with SRC.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["scale"], row["query"], row["phase"])
            data[key] = float(row["median_ms"])
    return data


def derive(data: dict):
    rows = []
    for scale in SCALES:
        for query in sorted({q for _, q, _ in data}):
            base = data.get((scale, query, "baseline"))
            indexed = data.get((scale, query, "indexed"))
            if base is None or indexed is None:
                continue
            rows.append({
                "scale": scale,
                "scale_label": SCALE_LABEL[scale],
                "query": query,
                "baseline_median_ms": f"{base:.2f}",
                "indexed_median_ms": f"{indexed:.2f}",
                "speedup_x": f"{base / indexed:.2f}" if indexed else "",
                # 单连接串行吞吐上限 = 1000 / 单请求中位数耗时(ms)
                "baseline_qps": f"{1000 / base:.2f}" if base else "",
                "indexed_qps": f"{1000 / indexed:.2f}" if indexed else "",
                "formula": "qps = 1000 / median_ms（单连接串行理论上限，非并发压测结果）",
            })
    return rows


def write_csv(rows):
    fields = ["scale", "scale_label", "query", "baseline_median_ms",
              "indexed_median_ms", "speedup_x", "baseline_qps", "indexed_qps", "formula"]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def write_svg(data: dict):
    W, H = 900, 460
    left, right, top, bottom = 80, 860, 60, 390
    x_step = (right - left) / (len(SCALES) - 1)
    y_min, y_max = -0.2, 3.5  # log10(ms): 0.63ms ~ 3162ms

    def x(i):
        return left + i * x_step

    def y(ms):
        v = math.log10(max(ms, 0.1))
        return bottom - (v - y_min) / (y_max - y_min) * (bottom - top)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
             f'width="{W}" height="{H}" font-family="Arial, sans-serif">',
             f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
             f'<text x="{left}" y="32" font-size="18" fill="#111827">Indexed latency by data scale (log10 ms)</text>',
             f'<text x="{left}" y="50" font-size="12" fill="#6b7280">Source: results.csv; median of 5 runs after 1 warm-up</text>']

    for tick in [0, 1, 2, 3]:
        yy = bottom - (tick - y_min) / (y_max - y_min) * (bottom - top)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" '
                     f'stroke="#e5e7eb" stroke-width="1"/>')
        parts.append(f'<text x="{left-12}" y="{yy+4:.1f}" font-size="11" fill="#6b7280" '
                     f'text-anchor="end">10^{tick}</text>')

    for i, scale in enumerate(SCALES):
        parts.append(f'<line x1="{x(i):.1f}" y1="{top}" x2="{x(i):.1f}" y2="{bottom}" '
                     f'stroke="#f3f4f6" stroke-width="1"/>')
        parts.append(f'<text x="{x(i):.1f}" y="{bottom+22}" font-size="13" fill="#374151" '
                     f'text-anchor="middle">{SCALE_LABEL[scale]}</text>')

    for query in CURVE_QUERIES:
        pts = []
        for i, scale in enumerate(SCALES):
            ms = data.get((scale, query, "indexed"))
            if ms is not None:
                pts.append(f"{x(i):.1f},{y(ms):.1f}")
                parts.append(f'<circle cx="{x(i):.1f}" cy="{y(ms):.1f}" r="4" '
                             f'fill="{COLORS[query]}"/>')
        parts.append(f'<polyline points="{" ".join(pts)}" fill="none" '
                     f'stroke="{COLORS[query]}" stroke-width="2.5"/>')

    legend_y = top + 10
    for query in CURVE_QUERIES:
        parts.append(f'<line x1="{right-190}" y1="{legend_y}" x2="{right-160}" y2="{legend_y}" '
                     f'stroke="{COLORS[query]}" stroke-width="2.5"/>')
        parts.append(f'<text x="{right-150}" y="{legend_y+4}" font-size="12" fill="#374151">'
                     f'{query.split("_")[0]}</text>')
        legend_y += 22

    parts.append(f'<text x="{left}" y="{H-24}" font-size="11" fill="#6b7280">'
                 f'Note: log scale. Lower is better. Not API-layer measurement.</text>')
    parts.append('</svg>')
    OUT_SVG.write_text("\n".join(parts), encoding="utf-8")


def main():
    data = load()
    rows = derive(data)
    write_csv(rows)
    write_svg(data)
    print(f"wrote {OUT_CSV} ({len(rows)} rows)")
    print(f"wrote {OUT_SVG}")


if __name__ == "__main__":
    main()
