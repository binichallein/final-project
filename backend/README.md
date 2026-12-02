# 后端骨架（B · 第二阶段交接版）

## 目录

- `app/config.py` 环境变量配置
- `app/db.py` 连接管理、只读连接 / 写事务边界、DECIMAL 序列化
- `app/queries.py` 全部 SQL，与 `../sql/03_sample_queries_template.sql` 一一对应
- `app/service.py` 服务层：Q1–Q8、V1–V2、下单事务、幂等、EXPLAIN 辅助
- `app/api.py` FastAPI 路由与参数校验
- `app/main.py` 应用入口
- `docs/API接口文档.md` 接口契约（C 按此开发）
- `docs/事务边界与并发控制方案.md` 事务与并发说明
- `docs/核心查询执行计划对比.md` 索引前后计划对比
- `scripts/mock_server.py` 标准库联调替身
- `tests/test_static.py` 不依赖数据库的静态自检

## 启动（有 MySQL 的环境）

```bash
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 填入数据库口令
set -a && source .env && set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

打开 `http://127.0.0.1:8000/docs` 查看自动生成接口文档。

## 无数据库时给 C 联调

```bash
python3 scripts/mock_server.py --port 8001
# 前端把 BASE_URL 改为 http://127.0.0.1:8001/api/v1
```

mock 数据仅供字段与交互调试，**不得写进报告或性能结果**。

## 自检

```bash
python3 tests/test_static.py -v
```

## 已知边界

- 幂等键为内存实现，多实例部署须换 Redis；
- `CHECK` 在 MySQL 5.7 不强制，校验在 API/服务层完成；
- 性能数值统一溯源到 `../benchmark/results.csv`，本骨架不自带虚构数值。
