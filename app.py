"""
E-Commerce Flask Backend
========================
Connects to MySQL using the schema defined in schema.sql.
Provides JWT authentication, product search (FULLTEXT),
cart management, order placement, and payment simulation.

Run:
    python app.py

API Base: http://localhost:5000/api
"""

import os
import uuid
import random
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error
import jwt
from werkzeug.security import generate_password_hash, check_password_hash

# ── App Setup ─────────────────────────────────────────────────────
app = Flask(__name__, static_folder="static", static_url_path="")
CORS(app, origins=["*"])

SECRET_KEY = os.environ.get("SECRET_KEY", "ecommerce-dev-secret-2025")

DB_CONFIG = {
    "host":     os.environ.get("DB_HOST",     "localhost"),
    "user":     os.environ.get("DB_USER",     "root"),
    "password": os.environ.get("DB_PASSWORD", "Patel_8222"),          # ← set your MySQL password
    "database": os.environ.get("DB_NAME",     "ecommerce_db"),
    "autocommit": app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000))),
}

# ── DB Helper ─────────────────────────────────────────────────────
def get_db():
    """Returns a new MySQL connection. Caller must close it."""
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as e:
        raise RuntimeError(f"DB connection failed: {e}")

# ── Auth Decorator ────────────────────────────────────────────────
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        token = auth.replace("Bearer ", "").strip()
        if not token:
            return jsonify({"error": "Authorization token required"}), 401
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            request.user_id = payload["user_id"]
            request.user_email = payload["email"]
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired, please log in again"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401
        return f(*args, **kwargs)
    return decorated

def make_token(user_id: str, email: str) -> str:
    payload = {
        "user_id": user_id,
        "email":   email,
        "exp":     datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

# ── Serve Frontend ────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("static", "index.html")

# ═══════════════════════════════════════════════════════════════
#  AUTH  —  /api/auth/*
# ═══════════════════════════════════════════════════════════════

@app.route("/api/auth/register", methods=["POST"])
def register():
    """
    POST /api/auth/register
    Body: { email, password, phone? }
    Returns: { token, user }
    """
    data = request.get_json() or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")
    phone    = data.get("phone", "").strip()

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT user_id FROM Users WHERE email = %s", (email,))
        if cur.fetchone():
            return jsonify({"error": "Email already registered"}), 409

        uid = str(uuid.uuid4())
        ph  = generate_password_hash(password)
        cur.execute(
            "INSERT INTO Users (user_id, email, phone, password_hash) VALUES (%s,%s,%s,%s)",
            (uid, email, phone, ph),
        )
        conn.commit()
        return jsonify({"token": make_token(uid, email),
                        "user":  {"user_id": uid, "email": email}}), 201
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()


@app.route("/api/auth/login", methods=["POST"])
def login():
    """
    POST /api/auth/login
    Body: { email, password }
    Returns: { token, user }
    """
    data     = request.get_json() or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT * FROM Users WHERE email = %s", (email,))
        user = cur.fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Invalid email or password"}), 401

        return jsonify({
            "token": make_token(user["user_id"], user["email"]),
            "user":  {"user_id": user["user_id"], "email": user["email"]},
        })
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  CATEGORIES  —  /api/categories
# ═══════════════════════════════════════════════════════════════

@app.route("/api/categories", methods=["GET"])
def get_categories():
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT * FROM Categories ORDER BY name")
        return jsonify(cur.fetchall())
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  PRODUCTS  —  /api/products
# ═══════════════════════════════════════════════════════════════

@app.route("/api/products", methods=["GET"])
def get_products():
    """
    GET /api/products?search=wool&category_id=1
    Uses MySQL FULLTEXT MATCH...AGAINST for search (§1.3 GIN equivalent).
    Falls back to idx_products_category B-Tree index for category filter.
    """
    search      = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", "").strip()

    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        if search:
            # ── Full-text search: MATCH...AGAINST (search_vector equivalent) ──
            sql = """
                SELECT p.*,
                       c.name AS category_name,
                       MATCH(p.name, p.description)
                         AGAINST(%s IN NATURAL LANGUAGE MODE) AS relevance,
                       COALESCE(AVG(r.rating), 0) AS avg_rating,
                       COUNT(r.review_id)          AS review_count
                FROM Products p
                LEFT JOIN Categories c ON p.category_id = c.category_id
                LEFT JOIN Reviews    r ON p.product_id  = r.product_id
                WHERE MATCH(p.name, p.description)
                      AGAINST(%s IN NATURAL LANGUAGE MODE)
            """
            params = [search, search]
            if category_id:
                sql += " AND p.category_id = %s"
                params.append(category_id)
            sql += " GROUP BY p.product_id ORDER BY relevance DESC"
            cur.execute(sql, params)
        else:
            # ── Category filter hits idx_products_category (B-Tree) ──
            sql = """
                SELECT p.*,
                       c.name AS category_name,
                       COALESCE(AVG(r.rating), 0) AS avg_rating,
                       COUNT(r.review_id)          AS review_count
                FROM Products p
                LEFT JOIN Categories c ON p.category_id = c.category_id
                LEFT JOIN Reviews    r ON p.product_id  = r.product_id
            """
            params = []
            if category_id:
                sql += " WHERE p.category_id = %s"
                params.append(category_id)
            sql += " GROUP BY p.product_id ORDER BY p.created_at DESC"
            cur.execute(sql, params)

        products = cur.fetchall()
        for p in products:
            p["price"]      = float(p["price"])
            p["avg_rating"] = float(p["avg_rating"])
        return jsonify(products)
    finally:
        cur.close(); conn.close()


@app.route("/api/products/<product_id>", methods=["GET"])
def get_product(product_id):
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT p.*, c.name AS category_name,
                   COALESCE(AVG(r.rating), 0) AS avg_rating,
                   COUNT(r.review_id)          AS review_count
            FROM Products p
            LEFT JOIN Categories c ON p.category_id = c.category_id
            LEFT JOIN Reviews    r ON p.product_id  = r.product_id
            WHERE p.product_id = %s
            GROUP BY p.product_id
        """, (product_id,))
        product = cur.fetchone()
        if not product:
            return jsonify({"error": "Product not found"}), 404
        product["price"]      = float(product["price"])
        product["avg_rating"] = float(product["avg_rating"])
        return jsonify(product)
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  REVIEWS  —  /api/products/<id>/reviews
# ═══════════════════════════════════════════════════════════════

@app.route("/api/products/<product_id>/reviews", methods=["GET"])
def get_reviews(product_id):
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT r.review_id, r.rating, r.body, r.created_at, u.email
            FROM Reviews r
            JOIN Users u ON r.user_id = u.user_id
            WHERE r.product_id = %s
            ORDER BY r.created_at DESC
        """, (product_id,))
        return jsonify(cur.fetchall())
    finally:
        cur.close(); conn.close()


@app.route("/api/products/<product_id>/reviews", methods=["POST"])
@token_required
def add_review(product_id):
    """
    POST /api/products/<id>/reviews   (auth required)
    Body: { rating: 1-5, body: "..." }
    INSERT INTO Reviews (product_id, user_id, rating, body)
    """
    data   = request.get_json() or {}
    rating = data.get("rating")
    body   = data.get("body", "").strip()

    if rating is None or not (1 <= int(rating) <= 5):
        return jsonify({"error": "Rating must be between 1 and 5"}), 400

    conn = get_db()
    cur  = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO Reviews (review_id, product_id, user_id, rating, body) VALUES (%s,%s,%s,%s,%s)",
            (str(uuid.uuid4()), product_id, request.user_id, int(rating), body),
        )
        conn.commit()
        return jsonify({"message": "Review submitted"}), 201
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  CART  —  /api/cart
# ═══════════════════════════════════════════════════════════════

@app.route("/api/cart", methods=["GET"])
@token_required
def get_cart():
    """
    GET /api/cart   (auth required)
    SELECT c.*, p.name, p.price, p.stock_qty FROM Cart c JOIN Products p ...
    WHERE c.user_id = ?
    """
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT c.cart_id, c.product_id, c.quantity, c.added_at,
                   p.name, p.price, p.stock_qty, p.description,
                   cat.name AS category_name
            FROM Cart c
            JOIN Products   p   ON c.product_id  = p.product_id
            LEFT JOIN Categories cat ON p.category_id = cat.category_id
            WHERE c.user_id = %s
            ORDER BY c.added_at DESC
        """, (request.user_id,))
        items = cur.fetchall()
        for item in items:
            item["price"] = float(item["price"])
        return jsonify(items)
    finally:
        cur.close(); conn.close()


@app.route("/api/cart", methods=["POST"])
@token_required
def add_to_cart():
    """
    POST /api/cart   (auth required)
    Body: { product_id, quantity? }
    INSERT INTO Cart or UPDATE quantity if already present.
    """
    data       = request.get_json() or {}
    product_id = data.get("product_id")
    quantity   = int(data.get("quantity", 1))

    if not product_id:
        return jsonify({"error": "product_id required"}), 400

    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        cur.execute("SELECT stock_qty, name FROM Products WHERE product_id = %s", (product_id,))
        prod = cur.fetchone()
        if not prod:
            return jsonify({"error": "Product not found"}), 404
        if prod["stock_qty"] == 0:
            return jsonify({"error": f"{prod['name']} is out of stock"}), 400

        cur.execute(
            "SELECT cart_id, quantity FROM Cart WHERE user_id = %s AND product_id = %s",
            (request.user_id, product_id),
        )
        existing = cur.fetchone()
        if existing:
            cur.execute(
                "UPDATE Cart SET quantity = quantity + %s WHERE cart_id = %s",
                (quantity, existing["cart_id"]),
            )
        else:
            cur.execute(
                "INSERT INTO Cart (cart_id, user_id, product_id, quantity) VALUES (%s,%s,%s,%s)",
                (str(uuid.uuid4()), request.user_id, product_id, quantity),
            )
        conn.commit()
        return jsonify({"message": "Added to cart"}), 200
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()


@app.route("/api/cart/<product_id>", methods=["PUT"])
@token_required
def update_cart(product_id):
    """
    PUT /api/cart/<product_id>   (auth required)
    Body: { quantity }  — set to 0 to remove
    """
    data     = request.get_json() or {}
    quantity = int(data.get("quantity", 1))

    conn = get_db()
    cur  = conn.cursor()
    try:
        if quantity <= 0:
            cur.execute("DELETE FROM Cart WHERE user_id=%s AND product_id=%s",
                        (request.user_id, product_id))
        else:
            cur.execute("UPDATE Cart SET quantity=%s WHERE user_id=%s AND product_id=%s",
                        (quantity, request.user_id, product_id))
        conn.commit()
        return jsonify({"message": "Cart updated"})
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()


@app.route("/api/cart/<product_id>", methods=["DELETE"])
@token_required
def remove_from_cart(product_id):
    """DELETE /api/cart/<product_id>   (auth required)"""
    conn = get_db()
    cur  = conn.cursor()
    try:
        cur.execute("DELETE FROM Cart WHERE user_id=%s AND product_id=%s",
                    (request.user_id, product_id))
        conn.commit()
        return jsonify({"message": "Removed from cart"})
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  ORDERS  —  /api/orders
# ═══════════════════════════════════════════════════════════════

@app.route("/api/orders", methods=["GET"])
@token_required
def get_orders():
    """
    GET /api/orders   (auth required)
    Uses idx_orders_user composite index for fast retrieval.
    """
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        # idx_orders_user (user_id, placed_at) hit here
        cur.execute("""
            SELECT o.order_id, o.status, o.total_amount, o.placed_at,
                   pay.method, pay.status AS pay_status, pay.paid_at
            FROM Orders  o
            LEFT JOIN Payments pay ON o.order_id = pay.order_id
            WHERE o.user_id = %s
            ORDER BY o.placed_at DESC
        """, (request.user_id,))
        orders = cur.fetchall()

        for order in orders:
            order["total_amount"] = float(order["total_amount"])
            # Fetch Order_Items for each order
            cur.execute("""
                SELECT oi.qty, oi.unit_price, p.name, p.product_id
                FROM Order_Items oi
                JOIN Products p ON oi.product_id = p.product_id
                WHERE oi.order_id = %s
            """, (order["order_id"],))
            items = cur.fetchall()
            for it in items:
                it["unit_price"] = float(it["unit_price"])
            order["items"] = items

        return jsonify(orders)
    finally:
        cur.close(); conn.close()


@app.route("/api/orders", methods=["POST"])
@token_required
def place_order():
    """
    POST /api/orders   (auth required)
    Converts current cart → Order + Order_Items + Payments (pending).
    Deducts stock_qty from Products.
    Clears Cart.
    """
    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        # ── Read cart ──────────────────────────────────────────────
        cur.execute("""
            SELECT c.product_id, c.quantity,
                   p.price, p.stock_qty, p.name
            FROM Cart c
            JOIN Products p ON c.product_id = p.product_id
            WHERE c.user_id = %s
        """, (request.user_id,))
        cart_items = cur.fetchall()

        if not cart_items:
            return jsonify({"error": "Cart is empty"}), 400

        # ── Validate stock ─────────────────────────────────────────
        for item in cart_items:
            if item["stock_qty"] < item["quantity"]:
                return jsonify({"error": f"Insufficient stock for '{item['name']}'"}), 400

        # ── Create Order ───────────────────────────────────────────
        order_id     = str(uuid.uuid4())
        total_amount = sum(float(i["price"]) * i["quantity"] for i in cart_items)

        cur.execute(
            "INSERT INTO Orders (order_id, user_id, status, total_amount) VALUES (%s,%s,%s,%s)",
            (order_id, request.user_id, "pending", total_amount),
        )

        # ── Create Order_Items + deduct stock ──────────────────────
        for item in cart_items:
            cur.execute(
                "INSERT INTO Order_Items (item_id, order_id, product_id, qty, unit_price) VALUES (%s,%s,%s,%s,%s)",
                (str(uuid.uuid4()), order_id, item["product_id"],
                 item["quantity"], float(item["price"])),
            )
            cur.execute(
                "UPDATE Products SET stock_qty = stock_qty - %s WHERE product_id = %s",
                (item["quantity"], item["product_id"]),
            )

        # ── Create pending Payment record ──────────────────────────
        cur.execute(
            "INSERT INTO Payments (payment_id, order_id, status) VALUES (%s,%s,%s)",
            (str(uuid.uuid4()), order_id, "pending"),
        )

        # ── Clear Cart ─────────────────────────────────────────────
        cur.execute("DELETE FROM Cart WHERE user_id = %s", (request.user_id,))

        conn.commit()
        return jsonify({
            "order_id":     order_id,
            "total_amount": total_amount,
            "status":       "pending",
            "message":      "Order placed — proceed to payment",
        }), 201
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  PAYMENT SIMULATION  —  /api/payment/<order_id>
# ═══════════════════════════════════════════════════════════════

@app.route("/api/payment/<order_id>", methods=["POST"])
@token_required
def simulate_payment(order_id):
    """
    POST /api/payment/<order_id>   (auth required)
    Body: { method: "Credit Card" | "UPI" | "COD" }

    Simulates a payment gateway:
      — 90% success rate for Credit Card / UPI
      — 100% success for COD
    Updates Payments.status and Orders.status accordingly.
    """
    data   = request.get_json() or {}
    method = data.get("method", "Credit Card")

    # Simulate gateway response
    if method == "COD":
        success = True
    else:
        success = random.random() < 0.90   # 90% success rate

    conn = get_db()
    cur  = conn.cursor(dictionary=True)
    try:
        # Verify order belongs to current user
        cur.execute(
            "SELECT order_id, status FROM Orders WHERE order_id=%s AND user_id=%s",
            (order_id, request.user_id),
        )
        order = cur.fetchone()
        if not order:
            return jsonify({"error": "Order not found"}), 404
        if order["status"] not in ("pending",):
            return jsonify({"error": f"Order is already {order['status']}"}), 400

        if success:
            cur.execute(
                "UPDATE Payments SET method=%s, status='paid', paid_at=NOW() WHERE order_id=%s",
                (method, order_id),
            )
            new_status = "processing" if method != "COD" else "pending"
            cur.execute(
                "UPDATE Orders SET status=%s WHERE order_id=%s",
                (new_status, order_id),
            )
        else:
            cur.execute(
                "UPDATE Payments SET method=%s, status='failed' WHERE order_id=%s",
                (method, order_id),
            )

        conn.commit()
        return jsonify({
            "success": success,
            "method":  method,
            "status":  "paid" if success else "failed",
            "message": (
                "Payment successful! Order is being processed." if success
                else "Payment declined. Please check your card details and try again."
            ),
        })
    except Error as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cur.close(); conn.close()

# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 55)
    print("  E-Commerce API  →  http://localhost:5000")
    print("  Frontend        →  http://localhost:5000")
    print("=" * 55)
    app.run(debug=True, port=5000)
