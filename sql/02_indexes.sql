-- ============================================================
-- 分析型二级索引（在 01_schema.sql 之后执行）
-- 基线 = 建表脚本自带的主键 / 唯一键 / 外键索引
-- 本文件中的每条索引对应 03_sample_queries.sql 中的一条查询，
-- 实测提升幅度见 benchmark/results.csv 与报告「索引策略」节
-- ============================================================
USE depot_sales;

-- Q1 月度销售趋势: 状态过滤 + 时间范围
CREATE INDEX ix_orders_state_time ON sale_orders (order_state, ordered_at);

-- Q2 单仓销售统计: 仓库过滤 + 时间范围
CREATE INDEX ix_orders_depot_time ON sale_orders (fulfilled_by, ordered_at);

-- Q4 客户订单历史: 客户过滤 + 时间倒序
CREATE INDEX ix_orders_buyer_time ON sale_orders (buyer_id, ordered_at);

-- Q3 / Q7 商品与品类销售聚合: 覆盖索引，免回表
CREATE INDEX ix_lines_item_cover ON sale_lines (item_id, qty, unit_price, line_total);

-- Q5 商品名称前缀检索
CREATE INDEX ix_items_name ON items (item_name);

-- Q6 员工登录审计: 员工过滤 + 时间范围
CREATE INDEX ix_audit_staff_time ON session_audit (staff_id, signed_in_at);

-- 批量装载数据后务必执行:
--   ANALYZE TABLE sale_orders, sale_lines, items, session_audit;
-- 否则统计信息过期会导致优化器放弃新建索引(实测已复现)。
--
-- 说明: 当上述复合索引的前缀覆盖外键列时, MySQL 会自动删除
-- 建表时生成的同列冗余外键索引(fk_orders_buyer / fk_orders_depot /
-- fk_lines_item), 无需手动 DROP, 写放大随之降低。
