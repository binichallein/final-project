-- ============================================================
-- 种子数据事后校验（装载后执行, 全部计数应为 0）
-- ============================================================
USE depot_sales;

-- A1 订单行金额恒等式（生成列保证, 复核）
SELECT COUNT(*) AS bad_line_total
FROM sale_lines
WHERE line_total <> ROUND(qty * unit_price, 2);

-- A2 非法数量
SELECT COUNT(*) AS bad_qty FROM sale_lines WHERE qty <= 0;
SELECT COUNT(*) AS negative_stock FROM stock_levels WHERE qty_on_hand < 0;

-- A3 订单时间早于买家注册时间
SELECT COUNT(*) AS time_travel_orders
FROM sale_orders o JOIN buyers b ON b.buyer_id = o.buyer_id
WHERE o.ordered_at < b.registered_at;

-- A4 同一订单重复商品（唯一约束保证, 复核）
SELECT COUNT(*) AS dup_lines FROM (
  SELECT order_id, item_id
  FROM sale_lines
  GROUP BY order_id, item_id HAVING COUNT(*) > 1
) t;

-- A5 孤儿外键（外键约束保证, 复核）
SELECT COUNT(*) AS orphan_lines
FROM sale_lines l LEFT JOIN sale_orders o ON o.order_id = l.order_id
WHERE o.order_id IS NULL;

-- A6 文本首尾空白残留
SELECT COUNT(*) AS untrimmed_names
FROM items WHERE item_name <> TRIM(item_name);

-- 行数总览（非校验, 供报告引用）
SELECT 'depots' AS tbl, COUNT(*) AS n FROM depots
UNION ALL SELECT 'staff_accounts', COUNT(*) FROM staff_accounts
UNION ALL SELECT 'session_audit', COUNT(*) FROM session_audit
UNION ALL SELECT 'vendors', COUNT(*) FROM vendors
UNION ALL SELECT 'item_categories', COUNT(*) FROM item_categories
UNION ALL SELECT 'buyers', COUNT(*) FROM buyers
UNION ALL SELECT 'items', COUNT(*) FROM items
UNION ALL SELECT 'stock_levels', COUNT(*) FROM stock_levels
UNION ALL SELECT 'sale_orders', COUNT(*) FROM sale_orders
UNION ALL SELECT 'sale_lines', COUNT(*) FROM sale_lines;
