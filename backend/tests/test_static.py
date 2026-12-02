"""静态自检：不依赖 MySQL，验证第二阶段骨架的结构约束。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
SQL = ROOT.parent / "sql"


class StaticChecks(unittest.TestCase):
    def test_all_modules_compile(self):
        for path in APP.glob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")

    def test_no_string_interpolation_in_sql(self):
        text = (APP / "queries.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"f[\"']", text), "queries.py 不应使用 f-string 拼 SQL")
        self.assertIsNone(re.search(r"\.format\(", text), "queries.py 不应使用 format 拼 SQL")

    def test_all_eight_queries_present(self):
        text = (APP / "queries.py").read_text(encoding="utf-8")
        for name in ("Q1_MONTHLY_SALES", "Q2_DEPOT_SALES", "Q3_TOP_ITEMS",
                     "Q4_BUYER_HISTORY", "Q5_NAME_PREFIX", "Q6_STAFF_AUDIT",
                     "Q7_RECENT_STATE", "Q8_DEPOT_RECENT", "V1_LOW_STOCK",
                     "V2_DEPOT_STOCK_VALUE"):
            self.assertIn(name, text)

    def test_schema_freeze_marker_exists(self):
        readme = (ROOT.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("冻结", readme)

    def test_seed_scales_present(self):
        seed = ROOT.parent / "seed"
        for name in ("seed_small.sql", "seed_medium.sql", "seed_large.sql"):
            self.assertTrue((seed / name).exists(), name)

    def test_explain_count(self):
        explain = ROOT.parent / "benchmark" / "explain"
        self.assertEqual(len(list(explain.glob("*.txt"))), 48)

    def test_frontend_cannot_connect_db(self):
        api = (APP / "api.py").read_text(encoding="utf-8")
        self.assertNotIn("pymysql", api, "API 层不得直接引用数据库驱动")


if __name__ == "__main__":
    unittest.main(verbosity=2)
