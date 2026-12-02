"""数据库连接与事务边界。

约束：
- 服务层不拼 SQL 字符串，所有语句放在 queries.py，用 pymysql 参数化占位符。
- 每个请求一个连接；事务性操作显式 begin/commit/rollback。
- 前端不得直连数据库，只能通过本模块所在的 API 层访问。
"""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

import pymysql
import pymysql.cursors

from .config import settings


def _connect() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name,
        charset=settings.db_charset,
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
    )


@contextmanager
def read_conn() -> Iterator[pymysql.connections.Connection]:
    """只读查询连接：退出时回滚只读事务并关闭连接。"""
    conn = _connect()
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@contextmanager
def write_tx() -> Iterator[pymysql.connections.Connection]:
    """写事务：正常退出提交，任何异常回滚。

    事务边界由服务层决定，本函数只负责实现，不决定业务语义。
    """
    conn = _connect()
    try:
        conn.begin()
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def jsonable(value: Any) -> Any:
    """把 DECIMAL / 日期转成 JSON 可序列化类型，避免前端拿到字符串对象。"""
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value
