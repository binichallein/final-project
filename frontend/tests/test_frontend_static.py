#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前端静态自检（不需要浏览器、数据库或网络）。

用法：python3 frontend/tests/test_frontend_static.py -v
"""
from __future__ import annotations

import csv
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FE = ROOT / "frontend"
API_PY = ROOT / "backend" / "app" / "api.py"


def frontend_sources() -> str:
    files = [FE / "index.html", FE / "styles.css", *sorted((FE / "js").glob("*.js"))]
    return "\n".join(p.read_text(encoding="utf-8") for p in files)


class FrontendStaticTest(unittest.TestCase):
    def test_no_database_access(self):
        """分工方案：前端仅调用后端接口，不直连数据库。"""
        src = frontend_sources().lower()
        for banned in ("pymysql", "mysql://", "db_password", "db_user", ":3306", ":3307"):
            self.assertNotIn(banned, src, f"前端出现了数据库相关内容：{banned}")

    def test_every_frontend_path_exists_in_backend(self):
        """api.js 调用的每个路径都必须在 backend/app/api.py 中有对应路由。"""
        api_js = (FE / "js" / "api.js").read_text(encoding="utf-8")
        routes = set(re.findall(r'@router\.(?:get|post)\("([^"]+)"', API_PY.read_text(encoding="utf-8")))
        # 把 {buyer_id} 一类路径参数归一化
        norm = {re.sub(r"\{[^}]+\}", "{}", r) for r in routes}
        used = set(re.findall(r"request\('(?:GET|POST)', '([^']+)'(?!\s*\+)", api_js))
        # 带路径参数的调用写成 '/buyers/' + id + '/orders'
        for prefix, suffix in re.findall(r"request\('GET', '(/[a-z]+/)' \+ encodeURIComponent\([^)]*\) \+\s*'([^']+)'", api_js):
            used.add(prefix + "{}" + suffix)
        self.assertTrue(used, "没有解析到任何接口调用")
        missing = sorted(u for u in used if u not in norm)
        self.assertEqual(missing, [], f"前端调用了后端不存在的接口：{missing}")

    def test_all_queries_wired(self):
        """Q1–Q8、V1–V2 与下单接口都接到了页面上。"""
        html = (FE / "index.html").read_text(encoding="utf-8")
        for q in [f"Q{i}" for i in range(1, 9)] + ["V1", "V2"]:
            self.assertIn(f'data-query="{q}"', html, f"{q} 没有查询表单")
            self.assertIn(f'data-result="{q}"', html, f"{q} 没有结果区")
        self.assertIn('id="order-form"', html)

    def test_bench_data_matches_csv(self):
        """索引对比页的数值必须与 benchmark/derived_latency_throughput.csv 完全一致。"""
        js = (FE / "js" / "bench_data.js").read_text(encoding="utf-8")
        data = json.loads(re.search(r"window\.BENCH_DATA = (\[.*\]);", js, re.S).group(1))
        with (ROOT / "benchmark" / "derived_latency_throughput.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(data), len(rows))
        for d, r in zip(data, rows):
            self.assertEqual((d["scale"], d["query"]), (r["scale"], r["query"]))
            for k in ("baseline_median_ms", "indexed_median_ms", "speedup_x", "indexed_qps"):
                self.assertAlmostEqual(d[k], float(r[k]), places=6, msg=f"{r['scale']} {r['query']} {k}")

    def test_no_external_script_dependencies(self):
        """演示现场可能断网：脚本全部本地加载（字体走 CDN，断网有系统字体兜底）。"""
        html = (FE / "index.html").read_text(encoding="utf-8")
        self.assertFalse(re.search(r'<script[^>]+src="https?://', html), "不应依赖外部脚本")
        self.assertFalse(re.search(r"<script[^>]+type=\"module\"", html), "file:// 下 ES module 会被浏览器拦截")


if __name__ == "__main__":
    unittest.main()
