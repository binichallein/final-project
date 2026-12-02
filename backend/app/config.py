"""配置读取：全部来自环境变量，禁止把数据库口令写入代码或仓库。"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    db_host: str = os.getenv("DB_HOST", "127.0.0.1")
    db_port: int = int(os.getenv("DB_PORT", "3307"))
    db_user: str = os.getenv("DB_USER", "root")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_name: str = os.getenv("DB_NAME", "depot_sales")
    db_charset: str = "utf8mb4"
    # 幂等键存储地址；第二步先用内存实现，部署时替换为 Redis
    idempotency_backend: str = os.getenv("IDEMPOTENCY_BACKEND", "memory")


settings = Settings()
