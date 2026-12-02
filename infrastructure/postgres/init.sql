
-- ==========================================
-- OpsPilot Business Database
-- Phase 4 - Step 24
-- ==========================================

CREATE SCHEMA IF NOT EXISTS business;

-- ==========================================
-- 1. PRODUCTS TABLE
-- ==========================================

CREATE TABLE IF NOT EXISTS business.products (
    id INTEGER PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(100) NOT NULL,
    stock_quantity INTEGER NOT NULL
        CHECK (stock_quantity >= 0),
    reorder_level INTEGER NOT NULL
        CHECK (reorder_level >= 0)
);

-- ==========================================
-- 2. ORDER LINES TABLE
-- ==========================================

CREATE TABLE IF NOT EXISTS business.order_lines (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL
        REFERENCES business.products(id),
    sold_on DATE NOT NULL,
    quantity INTEGER NOT NULL
        CHECK (quantity > 0),
    unit_price_paise BIGINT NOT NULL
        CHECK (unit_price_paise >= 0)
);

-- ==========================================
-- 3. EXPENSES TABLE
-- ==========================================

CREATE TABLE IF NOT EXISTS business.expenses (
    id INTEGER PRIMARY KEY,
    category VARCHAR(100) NOT NULL,
    incurred_on DATE NOT NULL,
    amount_paise BIGINT NOT NULL
        CHECK (amount_paise >= 0)
);

-- ==========================================
-- 4. DATABASE INDEXES
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_orders_product
ON business.order_lines(product_id);

CREATE INDEX IF NOT EXISTS idx_orders_date
ON business.order_lines(sold_on);

CREATE INDEX IF NOT EXISTS idx_expenses_date
ON business.expenses(incurred_on);

-- ==========================================
-- 5. SYNTHETIC PRODUCT DATA
-- ==========================================

INSERT INTO business.products
(id, name, category, stock_quantity, reorder_level)
VALUES
(1, 'Wireless Headphones', 'Electronics', 45, 20),
(2, 'Mechanical Keyboard', 'Electronics', 12, 15),
(3, 'Wireless Mouse', 'Electronics', 8, 15),
(4, 'Laptop Stand', 'Accessories', 35, 10),
(5, 'USB-C Hub', 'Accessories', 6, 10),
(6, 'Power Bank', 'Electronics', 50, 20),
(7, 'Smart Watch', 'Electronics', 18, 10),
(8, 'Laptop Backpack', 'Accessories', 9, 15)
ON CONFLICT (id) DO NOTHING;

-- ==========================================
-- 6. SYNTHETIC SALES DATA
-- ==========================================

INSERT INTO business.order_lines
(id, product_id, sold_on, quantity, unit_price_paise)
VALUES
(1, 1, '2026-09-03', 12, 249900),
(2, 2, '2026-09-05', 8, 399900),
(3, 3, '2026-09-08', 15, 89900),
(4, 4, '2026-09-12', 10, 129900),
(5, 5, '2026-09-15', 7, 199900),
(6, 6, '2026-09-18', 20, 149900),
(7, 7, '2026-09-22', 9, 499900),
(8, 8, '2026-09-27', 11, 179900),
(9, 1, '2026-10-02', 25, 249900),
(10, 2, '2026-10-05', 18, 399900),
(11, 3, '2026-10-08', 30, 89900),
(12, 4, '2026-10-11', 16, 129900),
(13, 5, '2026-10-14', 12, 199900),
(14, 6, '2026-10-17', 35, 149900),
(15, 7, '2026-10-22', 14, 499900),
(16, 8, '2026-10-26', 20, 179900)
ON CONFLICT (id) DO NOTHING;

-- ==========================================
-- 7. SYNTHETIC EXPENSE DATA
-- ==========================================

INSERT INTO business.expenses
(id, category, incurred_on, amount_paise)
VALUES
(1, 'Rent', '2026-09-01', 2500000),
(2, 'Salaries', '2026-09-05', 6000000),
(3, 'Marketing', '2026-09-10', 1500000),
(4, 'Utilities', '2026-09-15', 500000),
(5, 'Logistics', '2026-09-25', 1200000),
(6, 'Rent', '2026-10-01', 2500000),
(7, 'Salaries', '2026-10-05', 6000000),
(8, 'Marketing', '2026-10-10', 2200000),
(9, 'Utilities', '2026-10-15', 650000),
(10, 'Logistics', '2026-10-25', 1800000)
ON CONFLICT (id) DO NOTHING;
