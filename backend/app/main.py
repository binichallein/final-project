"""FastAPI 入口。

启动：
    pip install -r requirements.txt
    cp ../.env.example ../.env && source ../.env
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import router

app = FastAPI(
    title="Depot Sales API",
    version="0.2.0-stage2",
    description="库存与销售管理系统后端骨架（第二阶段交接版）",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 演示环境；生产环境改为白名单
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
