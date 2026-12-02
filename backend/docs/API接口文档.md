# API 接口文档（第二阶段骨架版）

Base URL：`http://<host>:8000/api/v1`
响应格式：JSON。金额字段由 `DECIMAL` 转为 JSON number（两位小数），时间字段为 ISO 字符串。
所有查询接口均为只读；唯一写接口是 `POST /orders`，走显式事务。

> 协作边界：C 的前端只能调用下列接口，**不得直连数据库**。数据库账号只出现在后端环境变量中。

## 通用约定

| 项 | 说明 |
|---|---|
| 日期参数 | `YYYY-MM-DD HH:MM:SS`，含起始时刻 |
| 错误码 | 400 参数/业务规则非法；409 库存不足；500 数据库异常 |
| 幂等 | `POST /orders` 支持 `Idempotency-Key` 请求头，第二步用内存存储，上线前替换为 Redis |
| 参数化 | 所有 SQL 使用 `%s` 占位符，接口层不拼接 SQL 字符串 |

## 只读查询接口

| # | 方法与路径 | 查询参数 | 对应 SQL | 服务索引 |
|---|---|---|---|---|
| Q1 | `GET /sales/monthly` | `start_date`（默认 `2026-05-01 00:00:00`） | `queries.Q1_MONTHLY_SALES` | `ix_orders_state_time` |
| Q2 | `GET /sales/depot` | `depot_id`（默认 2）、`start_date` | `queries.Q2_DEPOT_SALES` | `ix_orders_depot_time` |
| Q3 | `GET /items/top` | 无 | `queries.Q3_TOP_ITEMS` | `ix_lines_item_cover` |
| Q4 | `GET /buyers/{buyer_id}/orders` | 路径参数 `buyer_id` | `queries.Q4_BUYER_HISTORY` | `ix_orders_buyer_time` |
| Q5 | `GET /items/search` | `prefix`（默认 `Prime A%`） | `queries.Q5_NAME_PREFIX` | `ix_items_name` |
| Q6 | `GET /audit/staff` | `staff_id`（默认 3）、`start_date` | `queries.Q6_STAFF_AUDIT` | `ix_audit_staff_time` |
| Q7 | `GET /orders/recent` | `state`（默认 `placed`）、`start_date` | `queries.Q7_RECENT_STATE` | `ix_orders_state_time` |
| Q8 | `GET /depots/{depot_id}/orders/recent` | 路径参数 `depot_id`、`start_date` | `queries.Q8_DEPOT_RECENT` | `ix_orders_depot_time` |
| V1 | `GET /views/low-stock` | 无 | `queries.V1_LOW_STOCK` | 走 `stock_levels` 主键 |
| V2 | `GET /views/depot-stock-value` | 无 | `queries.V2_DEPOT_STOCK_VALUE` | 走外键索引 |

### 响应示例

`GET /sales/monthly`

```json
[
  {"ym": "2026-05", "order_cnt": 4123, "revenue": 1289043.75},
  {"ym": "2026-06", "order_cnt": 4501, "revenue": 1402117.20}
]
```

`GET /items/top`

```json
[
  {"item_id": 1031, "sku": "SKU0001031", "item_name": "Prime Kit 362",
   "units_sold": 814, "revenue": 79612.34}
]
```

`GET /views/low-stock`

```json
[
  {"depot_id": 3, "depot_name": "Aliciaview Depot", "item_id": 221,
   "sku": "SKU0000221", "item_name": "Core Hub 836",
   "qty_on_hand": 4, "reorder_point": 20, "vendor_name": "Hanson-Gomez"}
]
```

## 写接口

### `POST /orders`

请求体：

```json
{
  "buyer_id": 7,
  "fulfilled_by": 2,
  "items": [
    {"item_id": 101, "qty": 3},
    {"item_id": 205, "qty": 1}
  ]
}
```

请求头：`Idempotency-Key: <全局唯一字符串>`（可选但强烈建议）。

成功响应（201）：

```json
{"order_id": 900001, "buyer_id": 7, "fulfilled_by": 2, "lines": 2}
```

失败响应：

```json
{"detail": "item 101 insufficient: 2"}
```

业务语义：
- 成交价取 `items.list_price` 当下值写入 `sale_lines.unit_price`，`line_total` 由数据库生成列计算；
- 库存按 `(depot_id, item_id)` 行锁扣减，锁顺序按 `item_id` 升序；
- 整个请求一个事务，任一步失败全部回滚。

## 执行计划接口

`GET /explain/{query_id}`：返回固定参数下的 `EXPLAIN` 行，`query_id` 取 `Q1_monthly_sales` … `Q8_depot_recent`。
该接口是 B 留存执行计划对比的辅助入口，不面向 C 的前端展示。

## 联调替身

本机若无 MySQL/FastAPI 环境，可运行 `scripts/mock_server.py`（仅依赖 Python 标准库），
它提供相同路径的假数据响应，**仅供前端调通字段与交互，不得用于任何性能数值或报告引用**。
