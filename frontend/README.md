# 前端（C · 第三阶段）

Depot Sales 控制台：查询表单、结果表格与图表、下单事务演示、索引前后对比。
纯 HTML + CSS + 原生 JS，**无构建步骤、无第三方脚本**，演示现场断网也能打开。

## 运行

```bash
# 1. 启动后端（真实数据，视频录制用这个）
cd backend && uvicorn app.main:app --port 8000
#    或者联调替身（只看字段和交互）
python3 backend/scripts/mock_server.py --port 8001

# 2. 打开页面（任选一种）
open frontend/index.html                                  # 直接双击也可以
python3 -m http.server 8090 -d frontend                  # 然后访问 http://127.0.0.1:8090
```

页面顶部「API 地址」默认 `http://127.0.0.1:8001/api/v1`（mock）。连真实后端改成 `http://127.0.0.1:8000/api/v1` 点「连接」，
地址会记在浏览器里；也可以用 `index.html?api=http://127.0.0.1:8000/api/v1` 直接指定。

连上 mock 时页面会出现黄色斜纹警示条，提醒这些数据不能写进报告。

## 页面与接口对应

| 页面 | 区块 | 接口 | 展示方式 |
|---|---|---|---|
| 销售 | 月度销售额 | Q1 `GET /sales/monthly` | 柱（销售额）+ 线（订单数）双轴图 + 表格 |
| 销售 | 单仓销售汇总 | Q2 `GET /sales/depot` | 两个指标数字 |
| 商品 | 销售额前十 | Q3 `GET /items/top` | 横向条形图 + 表格 |
| 商品 | 名称前缀搜索 | Q5 `GET /items/search` | 表格（自动补 `%`） |
| 订单 | 客户最近订单 | Q4 `GET /buyers/{id}/orders` | 表格 + 状态标签 |
| 订单 | 按状态看近期订单 | Q7 `GET /orders/recent` | 表格 |
| 订单 | 某仓近期发货 | Q8 `GET /depots/{id}/orders/recent` | 表格 + 状态标签 |
| 库存 | 低库存预警 | V1 `GET /views/low-stock` | 表格 + 库存刻度条（现有 / 补货点） |
| 库存 | 各仓库存货值 | V2 `GET /views/depot-stock-value` | 横向条形图 + 表格 |
| 下单 | 下单表单 | `POST /orders` + `Idempotency-Key` | 结果日志：201 / 409 回滚 / 400；重复提交比对订单号验证幂等 |
| 登录审计 | 员工登录记录 | Q6 `GET /audit/staff` | 表格 |
| 索引对比 | 加索引前后耗时 | 不调接口，读 `js/bench_data.js` | 对数轴分组条形图 + 表格，三档规模切换，负收益标红 |

## 目录

```
frontend/
├── index.html                  页面结构，7 个视图
├── styles.css                  样式（含深色模式、手机宽度适配）
├── js/api.js                   API 客户端：唯一发请求的地方，错误码转中文提示
├── js/charts.js                无依赖 SVG 图表
├── js/app.js                   路由、表单、渲染、下单、索引对比
├── js/bench_data.js            自动生成，勿手改
├── scripts/build_bench_data.py 从 benchmark/derived_latency_throughput.csv 生成 bench_data.js
└── tests/test_frontend_static.py 静态自检
```

## 数值口径

- 每个结果区上方的「往返 xx ms」是浏览器端计时（含网络与 JSON 解析），**不作为性能数据**，报告里的耗时一律引用 B 的结果文件；
- 「索引对比」页的数字逐条来自 `benchmark/derived_latency_throughput.csv`，测试会逐项比对；B 更新结果后运行
  `python3 frontend/scripts/build_bench_data.py` 重新生成；
- 前端不重新计算任何指标，倍数、QPS 均为派生表原值。

## 自检

```bash
python3 frontend/tests/test_frontend_static.py -v
```

5 项检查：不含数据库驱动与账号；前端调用的每个路径在 `backend/app/api.py` 中都存在；Q1–Q8、V1–V2、下单全部接入；
索引对比数值与派生表一致；不依赖外部脚本、不用 ES module（保证 `file://` 能打开）。

建议 D 在 `repo/.github/workflows/ci.yml` 的 static-check 里加一步：

```yaml
      - name: Frontend static tests
        run: python frontend/tests/test_frontend_static.py -v
```

## 已知边界

- mock 的下单接口固定返回同一订单号，无法演示 409 库存不足；409 与回滚需要连真实后端演示；
- mock 只认 `buyer_id=7`，其他客户 ID 会返回同样的样例数据；
- `GET /explain/{query_id}` 按 API 文档定位为 B 的辅助接口，前端不展示。
