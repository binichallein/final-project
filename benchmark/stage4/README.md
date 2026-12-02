# 第四阶段性能评估（真实后端）

对应分工方案「第四阶段：性能评估完成、数据结果定稿」。第三阶段只与联调替身走通，本目录记录第四阶段在真实 MySQL + FastAPI 上补齐的测量。

## 环境

| 项目 | 取值 |
|---|---|
| 数据库 | MySQL 8.0.28（macOS arm64 官方二进制），InnoDB，buffer pool 512MB，端口 3307 |
| 服务 | FastAPI + uvicorn（1 个进程）+ pymysql，`backend/` 原样启动（仅修复 D-01） |
| 主机 | Apple M4，客户端与服务同机、经 127.0.0.1 访问 |

完整取值（版本号、隔离级别、行数、校验结果）见 `environment.json`。A 的 `benchmark/results.csv` 测于 MySQL 5.7.44，机器不同，**两组绝对耗时不能直接比较**，可比较的是同一实例内的加速比。

## 脚本与输出

| 脚本 | 做什么 | 输出 |
|---|---|---|
| `run_stage4.py` | 三档数据依次装载 → `audit_seed.sql` 校验 → 基线计时 → 建索引 → 索引后计时；数据库层复用 A 的查询与口径，API 层原样调用 B 的 `bench_api.py`（每接口 30 次） | `../api_latency_results.csv`（索引后）、`api_latency_baseline.csv`、`db_same_instance_results.csv`、`explain_same_instance/`、`environment.json`、`row_counts.csv`、`audit_*.txt` |
| `api_overhead_breakdown.py` | 拆解轻量查询的 API 耗时：`/health`、建连、复用连接执行 Q7、完整 API | `api_overhead_breakdown.csv` |
| `load_api.py` | 1 / 4 / 16 / 32 个并发客户端持续请求，统计实际吞吐与 p50/p95/p99 | `load_test_results.csv` |
| `order_concurrency_check.py` | 经真实 `POST /orders` 并发下单后查库核对：防超卖、加锁顺序、幂等重放、幂等并发、原子回滚 | `order_concurrency_results.json`；加补丁后的结果 `order_concurrency_results_with_patch.json` |
| `summarize_and_plot.py` | 只读上述文件派生对照表与图 | `api_vs_db_summary.csv`、`cross_version_check.csv`、`figures/*.png` |

## 复现

```bash
# 1. 启动 MySQL（5.7+ / 8.0，端口 3307）与后端
export DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=root DB_PASSWORD=<口令> DB_NAME=depot_sales
cd backend && uvicorn app.main:app --port 8000 &   # 也可不启动，run_stage4.py 会自行拉起
cd ..

# 2. 三档测量（约 4 分钟；会 DROP 并重建 depot_sales，只在专用测试库运行）
python3 benchmark/stage4/run_stage4.py --mysql /path/to/bin/mysql --scales small medium large

# 3. 在百万行档、已建索引状态下
python3 benchmark/stage4/api_overhead_breakdown.py --runs 200
python3 benchmark/stage4/load_api.py --scale large --workers 1
python3 benchmark/stage4/order_concurrency_check.py   # 会改写 depot 2 两条库存并插入测试订单

# 4. 派生对照表与图
python3 benchmark/stage4/summarize_and_plot.py
```

`run_stage4.py` 以追加方式写结果文件，重测前先删除旧文件。数据库口令只从环境变量读取。

## 口径

- API 层与数据库层分开记录：`layer=api` 的数值只出现在 `../api_latency_results.csv` 与本目录的 API 文件中；
- `bench_api.py` 的吞吐列是单连接串行理论上限（1000 / 中位数），并发下的实际吞吐以 `load_test_results.csv` 为准；
- `load_api.py` 每个线程复用一条 HTTP keep-alive 连接；`bench_api.py` 每次请求新建连接（与 B 的脚本一致）。
