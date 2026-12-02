"""SQL 集中管理：与 sql/03_sample_queries_template.sql 一一对应。

每条查询都标注了服务它的分析索引，便于 B 做执行计划留档和数值溯源。
禁止在 service/api 层拼接 SQL 字符串，所有变量用 %s 参数化传入。
"""

# 带参数执行时 pymysql 会对整条 SQL 做 % 格式化，字面量 % 必须写成 %%
Q1_MONTHLY_SALES = """
SELECT DATE_FORMAT(o.ordered_at, '%%Y-%%m') AS ym,
       COUNT(DISTINCT o.order_id) AS order_cnt,
       SUM(l.line_total) AS revenue
FROM sale_orders o
JOIN sale_lines l ON l.order_id = o.order_id
WHERE o.order_state IN ('paid','shipped','closed')
  AND o.ordered_at >= %s
GROUP BY ym ORDER BY ym
"""  # ix_orders_state_time

Q2_DEPOT_SALES = """
SELECT COUNT(DISTINCT o.order_id) AS order_cnt,
       SUM(l.line_total) AS revenue
FROM sale_orders o
JOIN sale_lines l ON l.order_id = o.order_id
WHERE o.fulfilled_by = %s
  AND o.ordered_at >= %s
  AND o.order_state IN ('paid','shipped','closed')
"""  # ix_orders_depot_time；百万行档存在回表负收益，详见 docs/核心查询执行计划对比.md

Q3_TOP_ITEMS = """
SELECT i.item_id, i.sku, i.item_name,
       SUM(l.qty) AS units_sold, SUM(l.line_total) AS revenue
FROM sale_lines l
JOIN items i ON i.item_id = l.item_id
GROUP BY i.item_id, i.sku, i.item_name
ORDER BY revenue DESC LIMIT 10
"""  # ix_lines_item_cover（覆盖索引）

Q4_BUYER_HISTORY = """
SELECT o.order_id, o.ordered_at, o.order_state
FROM sale_orders o
WHERE o.buyer_id = %s
ORDER BY o.ordered_at DESC LIMIT 20
"""  # ix_orders_buyer_time

Q5_NAME_PREFIX = """
SELECT item_id, sku, item_name, list_price
FROM items WHERE item_name LIKE %s LIMIT 50
"""  # ix_items_name

Q6_STAFF_AUDIT = """
SELECT audit_id, signed_in_at, client_ip
FROM session_audit
WHERE staff_id = %s AND signed_in_at >= %s
ORDER BY signed_in_at DESC LIMIT 50
"""  # ix_audit_staff_time

Q7_RECENT_STATE = """
SELECT o.order_id, o.buyer_id, o.ordered_at
FROM sale_orders o
WHERE o.order_state = %s AND o.ordered_at >= %s
ORDER BY o.ordered_at DESC LIMIT 50
"""  # ix_orders_state_time

Q8_DEPOT_RECENT = """
SELECT o.order_id, o.ordered_at, o.order_state
FROM sale_orders o
WHERE o.fulfilled_by = %s AND o.ordered_at >= %s
ORDER BY o.ordered_at DESC LIMIT 50
"""  # ix_orders_depot_time

V1_LOW_STOCK = """
SELECT * FROM v_low_stock ORDER BY qty_on_hand ASC LIMIT 50
"""

V2_DEPOT_STOCK_VALUE = """
SELECT * FROM v_depot_stock_value ORDER BY stock_value DESC
"""

# 事务性写入：库存扣减与订单落库，详见 docs/事务边界与并发控制方案.md
SQL_LOCK_STOCK = """
SELECT qty_on_hand, reorder_point
FROM stock_levels
WHERE depot_id = %s AND item_id = %s FOR UPDATE
"""

SQL_INSERT_ORDER = """
INSERT INTO sale_orders (buyer_id, fulfilled_by, ordered_at, order_state)
VALUES (%s, %s, NOW(), 'paid')
"""

SQL_INSERT_LINE = """
INSERT INTO sale_lines (order_id, item_id, qty, unit_price)
VALUES (%s, %s, %s, %s)
"""

SQL_READ_LIST_PRICE = "SELECT list_price FROM items WHERE item_id = %s"

SQL_DEDUCT_STOCK = """
UPDATE stock_levels
SET qty_on_hand = qty_on_hand - %s
WHERE depot_id = %s AND item_id = %s
"""

SQL_EXPLAIN_TEMPLATE = "EXPLAIN {sql}"
