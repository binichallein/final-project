#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第四阶段结果汇总与绘图：只读结果文件，纯计算派生，不产生新的测量。

输入：
  benchmark/results.csv                       A 在 MySQL 5.7.44 上的数据库层实测（原样）
  benchmark/stage4/db_same_instance_results.csv  第四阶段同实例数据库层复测（MySQL 8.0.28）
  benchmark/api_latency_results.csv           API 层，索引后（B 的 bench_api.py 产出）
  benchmark/stage4/api_latency_baseline.csv   API 层，基线
  benchmark/stage4/load_test_results.csv      API 并发吞吐
  benchmark/stage4/api_overhead_breakdown.csv API 固定开销拆解
输出：
  benchmark/stage4/api_vs_db_summary.csv      同实例 API 层与数据库层对照，overhead = API 中位数 - 数据库层中位数
  benchmark/stage4/cross_version_check.csv    两个 MySQL 版本的索引加速比对照
  benchmark/stage4/figures/*.png
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
S4 = ROOT / "benchmark" / "stage4"
FIG = S4 / "figures"
FIG.mkdir(parents=True, exist_ok=True)
SCALES = ["small", "medium", "large"]
SCALE_LABEL = {"small": "1万行", "medium": "10万行", "large": "100万行"}
QUERIES = ["Q1_monthly_sales", "Q2_depot_sales", "Q3_top_items", "Q4_buyer_history", "Q5_name_prefix",
           "Q6_staff_audit", "Q7_recent_state", "Q8_depot_recent"]
VIEWS = ["V1_low_stock", "V2_depot_stock_value"]
PATH_TO_QUERY = {"/sales/monthly": "Q1_monthly_sales", "/sales/depot": "Q2_depot_sales",
                 "/items/top": "Q3_top_items", "/buyers/7/orders": "Q4_buyer_history",
                 "/items/search": "Q5_name_prefix", "/audit/staff": "Q6_staff_audit",
                 "/orders/recent": "Q7_recent_state", "/depots/2/orders/recent": "Q8_depot_recent",
                 "/views/low-stock": "V1_low_stock", "/views/depot-stock-value": "V2_depot_stock_value"}

plt.rcParams.update({"font.sans-serif": ["Hiragino Sans GB", "Arial Unicode MS", "Heiti TC", "DejaVu Sans"],
                     "axes.unicode_minus": False, "mathtext.fontset": "dejavusans", "figure.dpi": 150, "savefig.dpi": 200,
                     "savefig.bbox": "tight", "font.size": 10, "axes.titlesize": 11})
NAVY, BLUE, ORANGE, GREEN, RED, GREY = "#1F3A5F", "#2E6DA4", "#E07B39", "#2E8B57", "#C0392B", "#8A8F98"


def read(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def short(q):
    return q.split("_")[0]


def api_table(path):
    out = {}
    for r in read(path):
        query = PATH_TO_QUERY[r["url"].split("/api/v1", 1)[1]]
        out[(r["scale"], query)] = (float(r["median_ms"]), float(r["p95_ms"]))
    return out


def main() -> None:
    a57 = {(r["scale"], r["query"], r["phase"]): float(r["median_ms"]) for r in read(ROOT / "benchmark" / "results.csv")}
    s80 = {(r["scale"], r["query"], r["phase"]): float(r["median_ms"]) for r in read(S4 / "db_same_instance_results.csv")}
    api_idx = api_table(ROOT / "benchmark" / "api_latency_results.csv")
    api_base = api_table(S4 / "api_latency_baseline.csv")

    rows = []
    for scale in SCALES:
        for q in QUERIES + VIEWS:
            db_b, db_i = s80.get((scale, q, "baseline")), s80.get((scale, q, "indexed"))
            ab, ai = api_base.get((scale, q)), api_idx.get((scale, q))
            rows.append({
                "scale": scale, "query": q,
                "db_baseline_ms": f"{db_b:.2f}" if db_b is not None else "",
                "db_indexed_ms": f"{db_i:.2f}" if db_i is not None else "",
                "api_baseline_median_ms": f"{ab[0]:.2f}", "api_indexed_median_ms": f"{ai[0]:.2f}",
                "api_indexed_p95_ms": f"{ai[1]:.2f}",
                "api_overhead_ms": f"{ai[0] - db_i:.2f}" if db_i is not None else "",
                "db_speedup_x": f"{db_b / db_i:.2f}" if db_i else "",
                "api_speedup_x": f"{ab[0] / ai[0]:.2f}",
                "formula": "overhead = api_indexed_median - db_indexed_median（同一实例、同一参数）；speedup = baseline / indexed",
            })
    with (S4 / "api_vs_db_summary.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    cross = []
    for scale in SCALES:
        for q in QUERIES:
            b57, i57 = a57[(scale, q, "baseline")], a57[(scale, q, "indexed")]
            b80, i80 = s80[(scale, q, "baseline")], s80[(scale, q, "indexed")]
            sp57, sp80 = b57 / i57, b80 / i80
            sign = lambda x: "gain" if x >= 1.10 else ("loss" if x <= 0.95 else "flat")
            cross.append({"scale": scale, "query": q, "mysql57_baseline_ms": f"{b57:.2f}",
                          "mysql57_indexed_ms": f"{i57:.2f}", "mysql57_speedup_x": f"{sp57:.2f}",
                          "mysql80_baseline_ms": f"{b80:.2f}", "mysql80_indexed_ms": f"{i80:.2f}",
                          "mysql80_speedup_x": f"{sp80:.2f}", "mysql57_effect": sign(sp57),
                          "mysql80_effect": sign(sp80), "same_effect": sign(sp57) == sign(sp80),
                          "rule": "gain: speedup >= 1.10; loss: <= 0.95; otherwise flat"})
    with (S4 / "cross_version_check.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cross[0]))
        w.writeheader()
        w.writerows(cross)

    # 图：百万行档 数据库层 vs API 层（索引后）
    large = [r for r in rows if r["scale"] == "large"]
    fig, ax = plt.subplots(figsize=(9.2, 3.8))
    x = range(len(large))
    db = [float(r["db_indexed_ms"]) if r["db_indexed_ms"] else 0 for r in large]
    api = [float(r["api_indexed_median_ms"]) for r in large]
    ax.bar([i - 0.2 for i in x], db, width=0.4, color=BLUE, label="数据库层（同实例复测，中位数）")
    ax.bar([i + 0.2 for i in x], api, width=0.4, color=ORANGE, label="API 层（bench_api.py，中位数）")
    for i, (d, a) in enumerate(zip(db, api)):
        ax.text(i + 0.2, a * 1.12, f"{a:.1f}", ha="center", fontsize=7.5, color=ORANGE)
        if d:
            ax.text(i - 0.2, d * 1.12, f"{d:.2f}" if d < 10 else f"{d:.0f}", ha="center", fontsize=7.5, color=BLUE)
    ax.set_yscale("log")
    ax.set_xticks(list(x), [short(r["query"]) for r in large])
    ax.set_ylabel("中位耗时 ms（对数轴）")
    ax.set_title("百万行档、加索引后：数据库层与 API 层耗时对照（V1/V2 仅 API 层）")
    ax.legend(fontsize=8.5, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "fig_api_vs_db_large.png")
    plt.close(fig)

    # 图：API 层随规模变化
    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    palette = ["#1F3A5F", "#2E6DA4", "#C0392B", "#7FB3D5", "#2E8B57", "#8A8F98", "#E07B39", "#7D3C98", "#B7950B", "#117A65"]
    for k, q in enumerate(QUERIES + VIEWS):
        ys = [api_idx[(s, q)][0] for s in SCALES]
        ax.plot(range(3), ys, marker="o", color=palette[k], label=short(q))
        ax.text(2.06, ys[-1], short(q), fontsize=7.5, va="center", color=palette[k])
    ax.set_yscale("log")
    ax.set_xticks(range(3), [SCALE_LABEL[s] for s in SCALES])
    ax.set_xlim(-0.1, 2.35)
    ax.set_ylabel("API 层中位耗时 ms（对数轴）")
    ax.set_title("API 层耗时随数据规模的变化（加索引后，每接口 30 次中位数）")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "fig_api_scale.png")
    plt.close(fig)

    # 图：并发吞吐
    load = read(S4 / "load_test_results.csv")
    series = defaultdict(list)
    for r in load:
        series[r["query"]].append((int(r["concurrency"]), float(r["throughput_rps"]), float(r["p95_ms"])))
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.7))
    colors = {"Q4_buyer_history": BLUE, "Q7_recent_state": GREEN, "Q8_depot_recent": "#7D3C98",
              "Q2_depot_sales": ORANGE, "Q1_monthly_sales": RED}
    for q, pts in series.items():
        pts.sort()
        axes[0].plot([p[0] for p in pts], [p[1] for p in pts], marker="o", color=colors[q], label=short(q))
        axes[1].plot([p[0] for p in pts], [p[2] for p in pts], marker="o", color=colors[q], label=short(q))
    for ax, title, ylab in ((axes[0], "吞吐量（实际完成请求数/秒）", "req/s（对数轴）"),
                            (axes[1], "p95 延迟", "ms（对数轴）")):
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xticks([1, 4, 16, 32], ["1", "4", "16", "32"])
        ax.set_xlabel("并发客户端数")
        ax.set_ylabel(ylab)
        ax.set_title(title)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(fontsize=8, ncol=2)
    fig.suptitle("百万行档 API 并发测试（单进程 uvicorn，每档 10–15 秒）", fontsize=11, y=1.02)
    fig.tight_layout()
    fig.savefig(FIG / "fig_throughput.png")
    plt.close(fig)

    # 图：轻量查询耗时拆解
    br = read(S4 / "api_overhead_breakdown.csv")
    fig, ax = plt.subplots(figsize=(7.4, 2.6))
    labels = [r["component"] for r in br][::-1]
    vals = [float(r["median_ms"]) for r in br][::-1]
    ax.barh(range(len(vals)), vals, color=[NAVY, BLUE, BLUE, ORANGE, GREY][::-1][:len(vals)])
    for i, v in enumerate(vals):
        ax.text(v + 0.05, i, f"{v:.2f} ms", va="center", fontsize=8.5)
    ax.set_yticks(range(len(vals)), labels, fontsize=8.5)
    ax.set_xlabel("中位耗时 ms")
    ax.set_title("轻量查询的 API 耗时主要花在每请求新建数据库连接上（Q7，百万行档）")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "fig_overhead.png")
    plt.close(fig)

    # 图：两个 MySQL 版本的索引加速比
    big = [r for r in cross if r["scale"] == "large"]
    fig, ax = plt.subplots(figsize=(8.6, 3.5))
    x = range(len(big))
    s57 = [float(r["mysql57_speedup_x"]) for r in big]
    s80v = [float(r["mysql80_speedup_x"]) for r in big]
    ax.bar([i - 0.2 for i in x], s57, width=0.4, color=GREY, label="MySQL 5.7.44（A 实测，results.csv）")
    ax.bar([i + 0.2 for i in x], s80v, width=0.4, color=BLUE, label="MySQL 8.0.28（第四阶段复测）")
    for i, (u, v) in enumerate(zip(s57, s80v)):
        ax.text(i - 0.2, u * 1.1, f"{u:.2f}", ha="center", fontsize=7.5)
        ax.text(i + 0.2, v * 1.1, f"{v:.2f}", ha="center", fontsize=7.5, color=BLUE)
    ax.axhline(1, color="black", lw=0.8)
    ax.set_yscale("log")
    ax.set_xticks(list(x), [short(r["query"]) for r in big])
    ax.set_ylabel("加速比 = 基线 / 索引后（对数轴）")
    ax.set_title("百万行档索引加速比：两个 MySQL 版本结论方向一致")
    ax.legend(fontsize=8.5, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "fig_cross_version.png")
    plt.close(fig)
    print("wrote", S4 / "api_vs_db_summary.csv", S4 / "cross_version_check.csv", "and", len(list(FIG.glob('*.png'))), "figures")


if __name__ == "__main__":
    main()
