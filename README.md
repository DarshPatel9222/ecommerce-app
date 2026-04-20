# ARCA — E-Commerce Full-Stack Project

A complete e-commerce web app built with **Python Flask + MySQL + Vanilla JS**.  
Schema from DBMS Project Documentation §1.2–1.4.

---

## Project Structure

```
ecommerce/
├── app.py            ← Flask backend (all API routes)
├── schema.sql        ← MySQL schema + seed data
├── requirements.txt  ← Python dependencies
├── README.md
└── static/
    └── index.html    ← Frontend SPA (connected to Flask)
```

---

## Setup Instructions

### 1. MySQL — Create the Database

Open MySQL Workbench or terminal:

```bash
mysql -u root -p < schema.sql
```

Or paste `schema.sql` content into MySQL Workbench and run it.

---

### 2. Python — Install Dependencies

```bash
pip install -r requirements.txt
```

---

### 3. Configure Database Password

Open `app.py` and update `DB_CONFIG`:

```python
DB_CONFIG = {
    "host":     "localhost",
    "user":     "root",
    "password": "YOUR_MYSQL_PASSWORD",   # ← change this
    "database": "ecommerce_db",
}
```

Or use environment variables:

```bash
export DB_PASSWORD=your_password
```

---

### 4. Run the Backend

```bash
python app.py
```

Output:
```
═══════════════════════════════════════════════════════
  E-Commerce API  →  http://localhost:5000
  Frontend        →  http://localhost:5000
═══════════════════════════════════════════════════════
```

---

### 5. Open in Browser

```
http://localhost:5000
```

---

## Features

| Feature              | Implementation |
|----------------------|----------------|
| Login / Register     | JWT tokens, bcrypt password hashing |
| Product Search       | MySQL FULLTEXT MATCH...AGAINST (§1.3 GIN equivalent) |
| Category Filter      | B-Tree index on `category_id` (§1.3) |
| Cart System          | `Cart` table — per user, per product with quantity |
| Place Order          | Creates `Orders` + `Order_Items` rows, deducts `stock_qty` |
| Payment Simulation   | 90% success for Card/UPI, 100% for COD. Updates `Payments` table |
| Reviews              | `Reviews` table — rating (1–5) + body, shown per product |
| Order History        | Fetches with `idx_orders_user` composite index |

---

## API Endpoints

```
POST   /api/auth/register
POST   /api/auth/login
GET    /api/categories
GET    /api/products?search=&category_id=
GET    /api/products/<id>
GET    /api/products/<id>/reviews
POST   /api/products/<id>/reviews     [auth]
GET    /api/cart                      [auth]
POST   /api/cart                      [auth]
PUT    /api/cart/<product_id>         [auth]
DELETE /api/cart/<product_id>         [auth]
GET    /api/orders                    [auth]
POST   /api/orders                    [auth]
POST   /api/payment/<order_id>        [auth]
```

---

## Optimization Techniques (PDF §1.4)

| Technique | Implementation |
|-----------|---------------|
| Full-Text Search | `FULLTEXT INDEX ft_products (name, description)` |
| Composite B-Tree | `INDEX idx_orders_user (user_id, placed_at)` |
| Category Index | `INDEX idx_products_category (category_id)` |
| Partial Index | `INDEX idx_orders_pending (status, placed_at)` |
| Connection Pooling | Flask handles per-request connections |
