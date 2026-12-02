-- ============================================================
-- 库存与销售管理系统 数据库模式 v2（Track 1 / 任务A）
-- 目标引擎: MySQL 5.7+ / 8.0，存储引擎 InnoDB，字符集 utf8mb4
-- 设计要点:
--   1. 订单明细一层化: 订单行直接引用商品，取消旧版
--      order_items / product_order_items 两层冗余结构
--   2. 成交价快照: 订单行保存下单时单价 unit_price，
--      金额 line_total 为生成列，杜绝与商品现价不一致
--   3. 库存与商品档案分离: stock_levels 按 (仓库, 商品) 记账，
--      同一商品可存放于多个仓库
--   4. 订单显式绑定发货仓库 fulfilled_by，仓库维度统计
--      不再依赖"订单行所属商品恰好在哪个仓"的隐式推断
-- ============================================================

CREATE DATABASE IF NOT EXISTS depot_sales
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE depot_sales;

-- 依赖倒序清理，便于反复重建
DROP VIEW  IF EXISTS v_low_stock;
DROP VIEW  IF EXISTS v_depot_stock_value;
DROP TABLE IF EXISTS sale_lines;
DROP TABLE IF EXISTS sale_orders;
DROP TABLE IF EXISTS stock_levels;
DROP TABLE IF EXISTS items;
DROP TABLE IF EXISTS item_categories;
DROP TABLE IF EXISTS vendors;
DROP TABLE IF EXISTS buyers;
DROP TABLE IF EXISTS session_audit;
DROP TABLE IF EXISTS staff_accounts;
DROP TABLE IF EXISTS depots;

-- ---------- 基础档案 ----------

CREATE TABLE depots (
    depot_id     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    depot_code   VARCHAR(16)  NOT NULL,
    depot_name   VARCHAR(120) NOT NULL,
    location     VARCHAR(255) NULL,
    opened_on    DATE         NULL,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                 ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_depots_code UNIQUE (depot_code)
) ENGINE=InnoDB;

CREATE TABLE staff_accounts (
    staff_id      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    login_name    VARCHAR(60)  NOT NULL,
    email         VARCHAR(190) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    account_role  ENUM('manager','operator') NOT NULL DEFAULT 'operator',
    depot_id      INT UNSIGNED NULL,
    enabled       TINYINT(1) NOT NULL DEFAULT 1,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                  ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_staff_login UNIQUE (login_name),
    CONSTRAINT uq_staff_email UNIQUE (email),
    CONSTRAINT fk_staff_depot FOREIGN KEY (depot_id)
        REFERENCES depots (depot_id)
) ENGINE=InnoDB;

CREATE TABLE session_audit (
    audit_id      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    staff_id      INT UNSIGNED NOT NULL,
    signed_in_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    client_ip     VARCHAR(45) NULL,
    client_agent  VARCHAR(255) NULL,
    CONSTRAINT fk_audit_staff FOREIGN KEY (staff_id)
        REFERENCES staff_accounts (staff_id)
) ENGINE=InnoDB;

CREATE TABLE vendors (
    vendor_id     INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    vendor_name   VARCHAR(160) NOT NULL,
    contact_person VARCHAR(120) NULL,
    contact_email VARCHAR(190) NULL,
    contact_phone VARCHAR(40)  NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                  ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE item_categories (
    category_id   INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(80) NOT NULL,
    remarks       VARCHAR(255) NULL,
    CONSTRAINT uq_category_name UNIQUE (category_name)
) ENGINE=InnoDB;

CREATE TABLE buyers (
    buyer_id      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(190) NULL,
    phone         VARCHAR(40)  NULL,
    ship_address  VARCHAR(255) NULL,
    registered_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                  ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ---------- 商品与库存 ----------

CREATE TABLE items (
    item_id      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    sku          VARCHAR(32)  NOT NULL,
    item_name    VARCHAR(160) NOT NULL,
    category_id  INT UNSIGNED NOT NULL,
    vendor_id    INT UNSIGNED NOT NULL,
    list_price   DECIMAL(10,2) NOT NULL,
    discontinued TINYINT(1) NOT NULL DEFAULT 0,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                 ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_items_sku UNIQUE (sku),
    CONSTRAINT fk_items_category FOREIGN KEY (category_id)
        REFERENCES item_categories (category_id),
    CONSTRAINT fk_items_vendor FOREIGN KEY (vendor_id)
        REFERENCES vendors (vendor_id),
    CONSTRAINT ck_items_price CHECK (list_price >= 0)
) ENGINE=InnoDB;

-- 库存账: 一个商品在多个仓库各有一条库存记录
CREATE TABLE stock_levels (
    depot_id     INT UNSIGNED NOT NULL,
    item_id      INT UNSIGNED NOT NULL,
    qty_on_hand  INT NOT NULL DEFAULT 0,
    reorder_point INT NOT NULL DEFAULT 20,
    updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                 ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (depot_id, item_id),
    CONSTRAINT fk_stock_depot FOREIGN KEY (depot_id)
        REFERENCES depots (depot_id),
    CONSTRAINT fk_stock_item FOREIGN KEY (item_id)
        REFERENCES items (item_id),
    CONSTRAINT ck_stock_qty CHECK (qty_on_hand >= 0)
) ENGINE=InnoDB;

-- ---------- 销售 ----------

CREATE TABLE sale_orders (
    order_id      BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    buyer_id      INT UNSIGNED NOT NULL,
    fulfilled_by  INT UNSIGNED NOT NULL,
    ordered_at    DATETIME NOT NULL,
    order_state   ENUM('placed','paid','shipped','closed','void')
                  NOT NULL DEFAULT 'placed',
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                  ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_orders_buyer FOREIGN KEY (buyer_id)
        REFERENCES buyers (buyer_id),
    CONSTRAINT fk_orders_depot FOREIGN KEY (fulfilled_by)
        REFERENCES depots (depot_id)
) ENGINE=InnoDB;

-- 订单行: 一层结构，(order_id, item_id) 天然去重
-- unit_price 为成交时点价格快照; line_total 由生成列保证恒等
CREATE TABLE sale_lines (
    line_id     BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    order_id    BIGINT UNSIGNED NOT NULL,
    item_id     INT UNSIGNED NOT NULL,
    qty         INT NOT NULL,
    unit_price  DECIMAL(10,2) NOT NULL,
    line_total  DECIMAL(12,2) AS (qty * unit_price) STORED,
    CONSTRAINT uq_line_order_item UNIQUE (order_id, item_id),
    CONSTRAINT fk_lines_order FOREIGN KEY (order_id)
        REFERENCES sale_orders (order_id),
    CONSTRAINT fk_lines_item FOREIGN KEY (item_id)
        REFERENCES items (item_id),
    CONSTRAINT ck_lines_qty CHECK (qty > 0)
) ENGINE=InnoDB;

-- ---------- 常用视图（供后端/前端复用） ----------

-- 低库存预警: 低于再订货点的 (仓库, 商品)
CREATE VIEW v_low_stock AS
SELECT d.depot_id, d.depot_name, i.item_id, i.sku, i.item_name,
       s.qty_on_hand, s.reorder_point, v.vendor_name
FROM stock_levels s
JOIN depots d ON d.depot_id = s.depot_id
JOIN items  i ON i.item_id  = s.item_id
JOIN vendors v ON v.vendor_id = i.vendor_id
WHERE s.qty_on_hand < s.reorder_point;

-- 各仓库库存货值（按现行标价估值）
CREATE VIEW v_depot_stock_value AS
SELECT d.depot_id, d.depot_name,
       COUNT(s.item_id)                    AS sku_count,
       COALESCE(SUM(s.qty_on_hand), 0)     AS total_units,
       COALESCE(SUM(s.qty_on_hand * i.list_price), 0) AS stock_value
FROM depots d
LEFT JOIN stock_levels s ON s.depot_id = d.depot_id
LEFT JOIN items i ON i.item_id = s.item_id
GROUP BY d.depot_id, d.depot_name;
