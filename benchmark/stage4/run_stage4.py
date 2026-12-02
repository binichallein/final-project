#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第四阶段性能评估编排脚本（性能评估完成、数据结果定稿）。

对 small / medium / large 三档数据依次执行：
  1. 装载 sql/01_schema.sql + seed/seed_<scale>.sql，运行 sql/audit_seed.sql（违例计数须为 0）；
  2. 基线阶段：同实例数据库层计时 + API 层计时；
  3. 执行 sql/02_indexes.sql 后：同实例数据库层计时 + API 层计时。

口径：
- API 层调用 B 的 backend/scripts/bench_api.py（原样调用，不修改），每个接口预热 1 次 + N 次；
  索引后结果写 benchmark/api_latency_results.csv（B 文档约定的文件名），基线结果写
  benchmark/stage4/api_latency_baseline.csv；
- 数据库层复用 A 的 scripts/bench_index.py 中的 QUERIES 与计时口径（预热 1 次 + 5 次取中位数），
  结果另存 benchmark/stage4/db_same_instance_results.csv 与 benchmark/stage4/explain_same_instance/，
  不覆盖 A 在 MySQL 5.7.44 上的 benchmark/results.csv 与 benchmark/explain/；
- 数据库口令只从环境变量读取，不写入任何文件。

用法：
    export DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=root DB_PASSWORD=...
    python3 benchmark/stage4/run_stage4.py --mysql /path/to/bin/mysql --scales small medium large
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "benchmark" / "stage4"
API_RESULTS = ROOT / "benchmark" / "api_latency_results.csv"
API_BASELINE = OUT / "api_latency_baseline.csv"
DB_RESULTS = OUT / "db_same_instance_results.csv"
EXPLAIN_DIR = OUT / "explain_same_instance"
DB_RUNS = 5  # 与 A 的 bench_index.py 一致

# 默认参数与 A 的 QUERIES、B 的 api.py 默认值一一对应，保证两层计时是同一条查询
ENDPOINTS = [
    ("Q1_monthly_sales", "/sales/monthly"),
    ("Q2_depot_sales", "/sales/depot"),
    ("Q3_top_items", "/items/top"),
    ("Q4_buyer_history", "/buyers/7/orders"),
    ("Q5_name_prefix", "/items/search"),
    ("Q6_staff_audit", "/audit/staff"),
    ("Q7_recent_state", "/orders/recent"),
    ("Q8_depot_recent", "/depots/2/orders/recent"),
    ("V1_low_stock", "/views/low-stock"),
    ("V2_depot_stock_value", "/views/depot-stock-value"),
]


def db_env() -> dict:
    return {"host": os.getenv("DB_HOST", "127.0.0.1"), "port": int(os.getenv("DB_PORT", "3307")),
            "user": os.getenv("DB_USER", "root"), "password": os.getenv("DB_PASSWORD", ""),
            "database": os.getenv("DB_NAME", "depot_sales")}


def load_a_queries() -> dict:
    spec = importlib.util.spec_from_file_location("bench_index", ROOT / "scripts" / "bench_index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.QUERIES


def run_sql_file(mysql: str, path: Path, capture: bool = False) -> str:
    env = db_env()
    cmd = [mysql, "-h", env["host"], "-P", str(env["port"]), "-u", env["user"],
           "--default-character-set=utf8mb4", "--batch"]
    with path.open("rb") as fh:
        res = subprocess.run(cmd, stdin=fh, capture_output=True, check=False,
                             env={**os.environ, "MYSQL_PWD": env["password"]})
    if res.returncode != 0:
        raise RuntimeError(f"{path.name} failed: {res.stderr.decode('utf-8', 'replace')[:500]}")
    return res.stdout.decode("utf-8") if capture else ""


def connect():
    env = db_env()
    return pymysql.connect(host=env["host"], port=env["port"], user=env["user"], password=env["password"],
                           database=env["database"], charset="utf8mb4")


def audit(mysql: str, scale: str) -> dict:
    text = run_sql_file(mysql, ROOT / "sql" / "audit_seed.sql", capture=True)
    (OUT / f"audit_{scale}.txt").write_text(text, encoding="utf-8")
    lines = [l for l in text.splitlines() if l.strip()]
    violations, counts, i = {}, {}, 0
    while i < len(lines):
        head = lines[i].split("\t")
        if head == ["tbl", "n"]:
            for row in lines[i + 1:]:
                name, n = row.split("\t")
                counts[name] = int(n)
            break
        violations[head[0]] = int(lines[i + 1])
        i += 2
    bad = {k: v for k, v in violations.items() if v != 0}
    if bad:
        raise RuntimeError(f"audit_seed violations on {scale}: {bad}")
    return {"violations": violations, "row_counts": counts}


def bench_db(scale: str, phase: str, queries: dict, version: str) -> list:
    EXPLAIN_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("ANALYZE TABLE sale_orders, sale_lines, items, session_audit, stock_levels")
            cur.fetchall()
            for qid, (sql, params, index_name) in queries.items():
                cur.execute(sql, params)
                cur.fetchall()
                timings = []
                for _ in range(DB_RUNS):
                    t0 = time.perf_counter()
                    cur.execute(sql, params)
                    cur.fetchall()
                    timings.append((time.perf_counter() - t0) * 1000)
                cur.execute("EXPLAIN " + sql, params)
                plan = cur.fetchall()
                (EXPLAIN_DIR / f"{scale}_{phase}_{qid}.txt").write_text(
                    "\n".join("\t".join(str(c) for c in r) for r in plan), encoding="utf-8")
                rows.append({"measured_at": datetime.now().isoformat(timespec="seconds"),
                             "mysql_version": version, "scale": scale, "phase": phase, "query": qid,
                             "index_name": index_name, "runs": DB_RUNS,
                             "median_ms": round(statistics.median(timings), 2),
                             "min_ms": round(min(timings), 2), "max_ms": round(max(timings), 2)})
                print(f"  db  {scale:6s} {phase:8s} {qid:20s} {rows[-1]['median_ms']:10.2f} ms", flush=True)
    finally:
        conn.close()
    new = not DB_RESULTS.exists()
    with DB_RESULTS.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
    return rows


def wait_health(api: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(api + "/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def bench_api(api: str, scale: str, runs: int, out: Path) -> None:
    script = ROOT / "backend" / "scripts" / "bench_api.py"
    for qid, path in ENDPOINTS:
        res = subprocess.run([sys.executable, str(script), "--url", api + path, "--scale", scale,
                              "--runs", str(runs), "--out", str(out)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"bench_api {path} failed: {res.stderr[-500:]}")
        row = json.loads(res.stdout.strip().splitlines()[-1])
        print(f"  api {scale:6s} {out.stem:28s} {qid:20s} {float(row['median_ms']):10.2f} ms "
              f"(p95 {row['p95_ms']})", flush=True)


def environment(api_runs: int, workers: int) -> dict:
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION(), @@innodb_buffer_pool_size, @@transaction_isolation, @@sql_mode")
        version, bp, iso, mode = cur.fetchone()
    conn.close()
    cpu = ""
    if platform.system() == "Darwin":
        cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    versions = {}
    for pkg in ("fastapi", "uvicorn", "pymysql", "pydantic"):
        try:
            versions[pkg] = __import__(pkg).__version__
        except Exception:
            versions[pkg] = "n/a"
    return {"measured_on": datetime.now().isoformat(timespec="seconds"), "mysql_version": version,
            "innodb_buffer_pool_mb": int(bp) // 1024 // 1024, "transaction_isolation": iso, "sql_mode": mode,
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})", "cpu": cpu,
            "python": platform.python_version(), "packages": versions, "uvicorn_workers": workers,
            "api_runs_per_endpoint": api_runs, "db_runs_per_query": DB_RUNS,
            "client_and_server": "same host, loopback 127.0.0.1"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mysql", required=True, help="mysql 命令行客户端路径")
    ap.add_argument("--scales", nargs="+", default=["small", "medium", "large"])
    ap.add_argument("--api", default="http://127.0.0.1:8000/api/v1")
    ap.add_argument("--api-runs", type=int, default=30)
    ap.add_argument("--workers", type=int, default=1, help="由本脚本启动 uvicorn 时的进程数")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    queries = load_a_queries()
    server = None
    if not wait_health(args.api, timeout=1):
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                   "--port", args.api.split(":")[2].split("/")[0], "--workers", str(args.workers),
                                   "--log-level", "warning"], cwd=ROOT / "backend")
    summary = {}
    try:
        for scale in args.scales:
            t0 = time.time()
            run_sql_file(args.mysql, ROOT / "sql" / "01_schema.sql")
            run_sql_file(args.mysql, ROOT / "seed" / f"seed_{scale}.sql")
            load_s = round(time.time() - t0, 1)
            checks = audit(args.mysql, scale)
            print(f"[{scale}] loaded in {load_s}s, audit ok, sale_lines = {checks['row_counts'].get('sale_lines')}",
                  flush=True)
            if not wait_health(args.api):
                raise RuntimeError("backend did not become healthy")
            conn = connect()
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION()")
                version = cur.fetchone()[0]
            conn.close()
            bench_db(scale, "baseline", queries, version)
            bench_api(args.api, scale, args.api_runs, API_BASELINE)
            run_sql_file(args.mysql, ROOT / "sql" / "02_indexes.sql")
            bench_db(scale, "indexed", queries, version)
            bench_api(args.api, scale, args.api_runs, API_RESULTS)
            summary[scale] = {"load_seconds": load_s, **checks}
        env = environment(args.api_runs, args.workers)
        (OUT / "environment.json").write_text(json.dumps({**env, "scales": summary}, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
        with (OUT / "row_counts.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["scale", "table", "rows"])
            for scale, info in summary.items():
                for table, n in info["row_counts"].items():
                    w.writerow([scale, table, n])
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
