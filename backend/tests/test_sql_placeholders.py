#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQL 占位符回归测试（第四阶段新增，不依赖数据库）。

pymysql 带参数执行时会对整条 SQL 做 Python % 格式化：字面量 % 必须写成 %%，
否则接口直接返回 500。第四阶段真实联调时 Q1 即因 '%Y-%m' 报错，本测试防止回归。

用法：python3 backend/tests/test_sql_placeholders.py -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import queries as Q  # noqa: E402

SQL_NAMES = [n for n in dir(Q) if n.isupper() and isinstance(getattr(Q, n), str)]


class SqlPlaceholderTest(unittest.TestCase):
    def test_every_statement_formats_with_its_placeholders(self):
        for name in SQL_NAMES:
            sql = getattr(Q, name)
            with self.subTest(sql=name):
                try:
                    sql % tuple(["?"] * sql.count("%s"))
                except (ValueError, TypeError) as exc:
                    self.fail(f"{name}: {exc}（字面量 % 须写成 %%）")

    def test_q1_month_format_survives_formatting(self):
        self.assertIn("'%Y-%m'", Q.Q1_MONTHLY_SALES % ("2026-05-01 00:00:00",))


if __name__ == "__main__":
    unittest.main()
