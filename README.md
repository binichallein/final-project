# Depot Sales 数据库应用（Track 1）

基于 MySQL 的仓储销售数据库应用：10 张表的第三范式模式、1 万 / 10 万 / 100 万行三档种子数据、FastAPI 服务层（11 个查询接口和带幂等键的下单事务）、无依赖的前端控制台，以及索引前后、数据库层与 API 层的性能评估。

## 交付链接

| 项目 | 链接 |
|---|---|
| 代码仓库 | https://github.com/binichallein/final-project |
| 书面报告 | [docs/report/DepotSales-report.pdf](docs/report/DepotSales-report.pdf)（仓库版去掉了学号） |
| 视频演示 | https://drive.google.com/file/d/1RtJUnjmtRbuQSNsy89z5OsovIkrzRpEI/view |

## 依赖

- MySQL 5.7+ 或 8.0（基准脚本默认连接 `127.0.0.1:3307`）
- Python 3.10+
  - 服务层：`backend/requirements.txt`（fastapi、uvicorn、pydantic、pymysql）
  - 数据生成与作图：faker、matplotlib
- 前端：纯 HTML + CSS + 原生 JS，无构建步骤、无第三方脚本

## 快速开始

### 1. 数据库

```bash
mysql -u root -p < sql/01_schema.sql          # 开头会 DROP 同名表，只在专用测试库执行
mysql -u root -p < seed/seed_small.sql        # 或 seed_medium.sql / seed_large.sql
mysql -u root -p < sql/audit_seed.sql         # 七项违例计数应为 0
mysql -u root -p < sql/02_indexes.sql
mysql -u root -p < sql/03_sample_queries.sql  # 示例查询，可直接执行
```

三档种子数据用固定随机种子生成，可以重新生成：

```bash
python3 scripts/gen_seed_data.py --scale large --out seed/seed_large.sql --seed 20261126
```

### 2. 服务层

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example .env        # 填入数据库口令；.env 已被 .gitignore 排除，不要提交
set -a && source .env && set +a
uvicorn app.main:app --host 0.0.0.0 --port 8000
# 接口文档：http://127.0.0.1:8000/docs
```

### 3. 前端

```bash
python3 -m http.server 8090 -d frontend
# 访问 http://127.0.0.1:8090/?api=http://127.0.0.1:8000/api/v1
```

没有数据库时可以用联调替身：`python3 backend/scripts/mock_server.py --port 8001`。替身数据只用于字段与交互调试，页面会显示黄色警示条，不能用于报告或性能结果。

## 复现性能结果

| 层次 | 结果文件 | 复现方式 |
|---|---|---|
| 数据库层（索引前后，MySQL 5.7.44） | `benchmark/results.csv`、`benchmark/explain/` | `scripts/bench_index.py`；派生表与规模曲线：`python3 benchmark/derive_metrics.py` |
| 数据库层同实例复测与 API 层（MySQL 8.0.28） | `benchmark/stage4/`、`benchmark/api_latency_results.csv` | 见 `benchmark/stage4/README.md` |

两组测量在不同机器和 MySQL 版本上完成，绝对耗时不能直接比较，可比较的是同一实例内的加速比。

## 自检与持续集成

```bash
python3 backend/tests/test_static.py -v
python3 backend/tests/test_sql_placeholders.py -v
python3 frontend/tests/test_frontend_static.py -v
python3 benchmark/derive_metrics.py   # 派生结果应与仓库中的文件一致
```

每次推送和合并请求都会由 `.github/workflows/ci.yml` 自动运行以上检查。

## 目录

| 路径 | 内容 |
|---|---|
| `sql/` | 建表、索引、示例查询（可执行版与占位符模板）、数据校验 |
| `seed/` | 三档种子 SQL |
| `scripts/` | 数据生成与清洗、索引基准、ER 图渲染 |
| `backend/` | 服务层、API、事务与并发控制方案、执行计划对比、压测与自检脚本；文档在 `backend/docs/` |
| `frontend/` | 7 个视图的控制台、无依赖 SVG 图表、自检；说明见 `frontend/README.md` |
| `frontend_contract/` | 前后端接口契约与最小联调页 |
| `benchmark/` | 实测记录、执行计划、派生吞吐表、规模曲线、第四阶段测量 |
| `docs/` | ER 图、数据库设计说明、协作规范（改写规范、贡献声明模板、数值溯源核查清单） |

## 数据库模式

数据库模式已在第二阶段冻结。此后任何表结构变更都须全员知会，并走合并请求流程。

## 已知问题

- 同一 `Idempotency-Key` 并发提交时会重复下单。修复补丁在 `backend/patches/0001-idempotency-inflight-reservation.patch`，合入前不要依赖并发重复提交的行为。
- 幂等键为内存存储，多进程或多实例部署须换成 Redis。
- MySQL 5.7 不强制 `CHECK` 约束，相关校验在 API 与服务层完成。

## 分工

| 角色 | 职责 |
|---|---|
| A 数据建模与 DBA | ER 图、模式设计、范式说明、索引策略、示例查询、数据生成 |
| B 后端与集成 | 服务层、API、事务与并发控制、核心查询、性能基准 |
| C 前端与交互 | 用户界面、查询表单、结果可视化、演示脚本 |
| D 统稿与交付 | 仓库结构与 README、持续集成、报告统稿、录屏剪辑、交付链接 |

协作流程见 `CONTRIBUTING.md`。

## 许可证

MIT，见 `LICENSE`。
