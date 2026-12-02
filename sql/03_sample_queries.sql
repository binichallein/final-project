-- ============================================================
-- 示例查询集：可直接执行版（参数固定为 bench_index.py 的基准参数）
-- 占位符版见 03_sample_queries_template.sql，供后端接口转换时使用
-- 参数取值与 benchmark/results.csv 的实测记录一一对应，保证可复现
-- ============================================================
USE depot_sales;

-- Q1 近六个月销售趋势（已成交口径: paid / shipped / closed）
-- 服务索引: ix_orders_state_time
SELECT DATE_FORMAT(o.ordered_at, '%Y-%m') AS ym,
       COUNT(DISTINCT o.order_id)         AS order_cnt,
       SUM(l.line_total)                  AS revenue
FROM sale_orders o
JOIN sale_lines l ON l.order_id = o.order_id
WHERE o.order_state IN ('paid','shipped','closed')
  AND o.ordered_at >= '2026-05-01 00:00:00'
GROUP BY ym
ORDER BY ym;

-- Q2 指定仓库在时间窗内的销售额与订单量
-- 服务索引: ix_orders_depot_time
SELECT COUNT(DISTINCT o.order_id) AS order_cnt,
       SUM(l.line_total)          AS revenue
FROM sale_orders o
JOIN sale_lines l ON l.order_id = o.order_id
WHERE o.fulfilled_by = 2
  AND o.ordered_at >= '2026-05-01 00:00:00'
  AND o.order_state IN ('paid','shipped','closed');

-- Q3 销售额 Top 10 商品
-- 服务索引: ix_lines_item_cover（覆盖聚合所需全部列）
SELECT i.item_id, i.sku, i.item_name,
       SUM(l.qty)        AS units_sold,
       SUM(l.line_total) AS revenue
FROM sale_lines l
JOIN items i ON i.item_id = l.item_id
GROUP BY i.item_id, i.sku, i.item_name
ORDER BY revenue DESC
LIMIT 10;

-- Q4 指定客户最近 20 笔订单
-- 服务索引: ix_orders_buyer_time（倒序扫描免排序）
SELECT o.order_id, o.ordered_at, o.order_state
FROM sale_orders o
WHERE o.buyer_id = 7
ORDER BY o.ordered_at DESC LIMIT 20;

-- Q5 商品名称前缀检索
-- 服务索引: ix_items_name
SELECT item_id, sku, item_name, list_price
FROM items
WHERE item_name LIKE 'Prime A%'
LIMIT 50;

-- Q6 指定员工某日以来的登录审计记录
-- 服务索引: ix_audit_staff_time
SELECT audit_id, signed_in_at, client_ip
FROM session_audit
WHERE staff_id = 3
  AND signed_in_at >= '2026-10-01 00:00:00'
ORDER BY signed_in_at DESC
LIMIT 50;

-- Q7 近一周新增待处理订单（选择性场景, 状态+时间双过滤）
-- 服务索引: ix_orders_state_time（倒序扫描免排序）
SELECT o.order_id, o.buyer_id, o.ordered_at
FROM sale_orders o
WHERE o.order_state = 'placed'
  AND o.ordered_at >= '2026-11-19 00:00:00'
ORDER BY o.ordered_at DESC LIMIT 50;

-- Q8 指定仓库近一周订单动态
-- 服务索引: ix_orders_depot_time
SELECT o.order_id, o.ordered_at, o.order_state
FROM sale_orders o
WHERE o.fulfilled_by = 2
  AND o.ordered_at >= '2026-11-19 00:00:00'
ORDER BY o.ordered_at DESC LIMIT 50;

-- V1 低库存预警（视图，走 stock_levels 主键与外键索引）
SELECT * FROM v_low_stock ORDER BY qty_on_hand ASC LIMIT 50;

-- V2 各仓库库存货值
SELECT * FROM v_depot_stock_value ORDER BY stock_value DESC;
