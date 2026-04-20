-- ═══════════════════════════════════════════════════════════════
--  E-COMMERCE DATABASE SCHEMA  (MySQL 8.0+)
--  Source: DBMS Project Documentation §1.2 – 1.4
-- ═══════════════════════════════════════════════════════════════

CREATE DATABASE IF NOT EXISTS ecommerce_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ecommerce_db;

-- ── Drop in reverse dependency order ─────────────────────────────
DROP TABLE IF EXISTS Reviews;
DROP TABLE IF EXISTS Cart;
DROP TABLE IF EXISTS Payments;
DROP TABLE IF EXISTS Order_Items;
DROP TABLE IF EXISTS Orders;
DROP TABLE IF EXISTS Products;
DROP TABLE IF EXISTS Users;
DROP TABLE IF EXISTS Categories;

-- ── Categories: self-referencing for subcategory hierarchy ────────
CREATE TABLE Categories (
  category_id INT PRIMARY KEY AUTO_INCREMENT,
  name        VARCHAR(100) NOT NULL,
  parent_id   INT DEFAULT NULL,
  FOREIGN KEY (parent_id) REFERENCES Categories(category_id)
);

-- ── Users ─────────────────────────────────────────────────────────
CREATE TABLE Users (
  user_id       CHAR(36)     PRIMARY KEY,
  email         VARCHAR(255) UNIQUE NOT NULL,
  phone         VARCHAR(20),
  password_hash TEXT         NOT NULL,
  created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- ── Products with FULLTEXT index for search optimization ──────────
--    (Equivalent to PDF's GIN index on search_vector)
CREATE TABLE Products (
  product_id  CHAR(36)       PRIMARY KEY,
  name        VARCHAR(255)   NOT NULL,
  description TEXT,
  price       DECIMAL(10,2)  NOT NULL,
  stock_qty   INT            DEFAULT 0,
  category_id INT,
  created_at  TIMESTAMP      DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (category_id) REFERENCES Categories(category_id),
  -- §1.3: GIN index equivalent — MySQL FULLTEXT for sub-ms keyword search
  FULLTEXT INDEX ft_products (name, description),
  -- §1.3: B-Tree index on frequently filtered column
  INDEX idx_products_category (category_id)
);

-- ── Orders ────────────────────────────────────────────────────────
CREATE TABLE Orders (
  order_id     CHAR(36)      PRIMARY KEY,
  user_id      CHAR(36)      NOT NULL,
  status       VARCHAR(50)   DEFAULT 'pending',   -- pending|processing|delivered
  total_amount DECIMAL(10,2),
  placed_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES Users(user_id),
  -- §1.3: Composite B-Tree index for fast order history per user
  INDEX idx_orders_user (user_id, placed_at),
  -- §1.4: Partial index equivalent — filter on pending status
  INDEX idx_orders_pending (status, placed_at)
);

-- ── Order_Items: captures unit_price snapshot at order time ───────
CREATE TABLE Order_Items (
  item_id    CHAR(36)      PRIMARY KEY,
  order_id   CHAR(36)      NOT NULL,
  product_id CHAR(36)      NOT NULL,
  qty        INT           NOT NULL,
  unit_price DECIMAL(10,2) NOT NULL,
  FOREIGN KEY (order_id)   REFERENCES Orders(order_id),
  FOREIGN KEY (product_id) REFERENCES Products(product_id)
);

-- ── Payments: one-to-one with Orders ─────────────────────────────
CREATE TABLE Payments (
  payment_id CHAR(36)    PRIMARY KEY,
  order_id   CHAR(36)    UNIQUE NOT NULL,
  method     VARCHAR(50),                  -- Credit Card | UPI | COD
  status     VARCHAR(50) DEFAULT 'pending',
  paid_at    TIMESTAMP   NULL,
  FOREIGN KEY (order_id) REFERENCES Orders(order_id)
);

-- ── Reviews ───────────────────────────────────────────────────────
CREATE TABLE Reviews (
  review_id  CHAR(36)   PRIMARY KEY,
  product_id CHAR(36)   NOT NULL,
  user_id    CHAR(36)   NOT NULL,
  rating     INT        CHECK (rating BETWEEN 1 AND 5),
  body       TEXT,
  created_at TIMESTAMP  DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (product_id) REFERENCES Products(product_id),
  FOREIGN KEY (user_id)    REFERENCES Users(user_id)
);

-- ── Cart ──────────────────────────────────────────────────────────
CREATE TABLE Cart (
  cart_id    CHAR(36)  PRIMARY KEY,
  user_id    CHAR(36)  NOT NULL,
  product_id CHAR(36)  NOT NULL,
  quantity   INT       DEFAULT 1,
  added_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id)    REFERENCES Users(user_id),
  FOREIGN KEY (product_id) REFERENCES Products(product_id),
  UNIQUE KEY uq_cart_item (user_id, product_id)
);


-- ═══════════════════════════════════════════════════════════════
--  SEED DATA
-- ═══════════════════════════════════════════════════════════════

INSERT INTO Categories (name) VALUES
  ('Outerwear'), ('Footwear'), ('Accessories'), ('Tops'), ('Bottoms');

INSERT INTO Products (product_id, name, description, price, stock_qty, category_id) VALUES
  (UUID(), 'Merino Wool Coat',
   'Luxuriously soft merino wool with a tailored silhouette. Perfect for colder months.',
   299.99, 12, 1),
  (UUID(), 'Leather Oxford',
   'Hand-stitched Italian leather upper with rubber sole. A timeless classic.',
   189.99, 8, 2),
  (UUID(), 'Silk Scarf',
   'Pure silk with geometric block print. Lightweight and incredibly versatile.',
   79.99, 20, 3),
  (UUID(), 'Cashmere Sweater',
   'Grade A cashmere in a relaxed slim cut. Exceptionally warm yet lightweight.',
   159.99, 0, 4),
  (UUID(), 'Structured Tote',
   'Premium vegan leather with gold magnetic clasp and interior pockets.',
   129.99, 10, 3),
  (UUID(), 'Tailored Trousers',
   'High-waisted wide-leg silhouette in premium wool blend fabric.',
   119.99, 18, 5),
  (UUID(), 'Puffer Jacket',
   'Water-resistant shell with recycled down fill. Packable design for travel.',
   249.99, 5, 1),
  (UUID(), 'Chelsea Boots',
   'Full-grain leather with elastic gusset. Commando sole for all conditions.',
   219.99, 14, 2),
  (UUID(), 'Linen Shirt',
   'Relaxed fit in 100% Belgian linen. Breathable and perfect for warm weather.',
   89.99, 25, 4);
-- ═══════════════════════════════════════════════════════════════
--  ENTITY RELATIONSHIPS — PDF §1.2
-- ═══════════════════════════════════════════════════════════════
--  Users    (1) ────< Orders      (many)
--  Orders   (1) ────< Order_Items (many)
--  Products (1) ────< Order_Items (many)
--  Orders   (1) ────1 Payments
--  Products (1) ────< Reviews     (many)
--  Users    (1) ────< Reviews     (many)
--  Categories self-references for subcategory hierarchy

-- ═══════════════════════════════════════════════════════════════
--  KEY QUERIES — PDF §1.3
-- ═══════════════════════════════════════════════════════════════

-- 1. Full-text product search (search_vector equivalent)
--    SELECT *, MATCH(name, description) AGAINST('wool' IN NATURAL LANGUAGE MODE) AS score
--    FROM Products WHERE MATCH(name, description) AGAINST('wool' IN NATURAL LANGUAGE MODE)
--    ORDER BY score DESC;

-- 2. User order history (composite index hits)
--    SELECT o.*, p.method, p.status AS pay_status
--    FROM Orders o JOIN Payments p ON o.order_id = p.order_id
--    WHERE o.user_id = ? ORDER BY o.placed_at DESC;

-- 3. Cart contents for a user
--    SELECT p.name, p.price, c.quantity, (p.price * c.quantity) AS line_total
--    FROM Cart c JOIN Products p ON c.product_id = p.product_id
--    WHERE c.user_id = ?;

-- 4. Pending orders only (partial index equivalent)
--    SELECT * FROM Orders WHERE status = 'pending' ORDER BY placed_at ASC;
