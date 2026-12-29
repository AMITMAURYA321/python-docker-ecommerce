from decimal import Decimal, InvalidOperation
import json
import os
import threading

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
import mysql.connector
from mysql.connector import Error as MySQLError

load_dotenv()

app = Flask(__name__)

_init_lock = threading.Lock()
_schema_initialized = False

PRODUCTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS products (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    category VARCHAR(100) NOT NULL DEFAULT 'General',
    stock INT NOT NULL DEFAULT 10
)
"""

ORDERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    customer_name VARCHAR(255) NOT NULL,
    items_json TEXT NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""


def _parse_bool(value, default=False):
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "required"}


def _get_database_name():
    db_name = os.getenv("MYSQL_DATABASE") or os.getenv("MYSQLDATABASE")
    return db_name.strip() if db_name and db_name.strip() else None


def get_db_connection():
    config = {
        "host": os.getenv("MYSQL_HOST", "mysql"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER"),
        "password": os.getenv("MYSQL_PASSWORD"),
        "connection_timeout": int(os.getenv("MYSQL_CONNECT_TIMEOUT", "10")),
    }
    db_name = _get_database_name()
    if db_name:
        config["database"] = db_name

    if _parse_bool(os.getenv("MYSQL_SSL"), default=False):
        config["ssl_disabled"] = False
        config["ssl_verify_cert"] = _parse_bool(
            os.getenv("MYSQL_SSL_VERIFY_CERT"), default=True
        )
        ssl_ca = os.getenv("MYSQL_SSL_CA")
        if ssl_ca:
            config["ssl_ca"] = ssl_ca
        elif os.path.exists("/etc/ssl/certs/ca-certificates.crt"):
            config["ssl_ca"] = "/etc/ssl/certs/ca-certificates.crt"

    return mysql.connector.connect(**config)


def _ensure_selected_database(connection):
    if _get_database_name():
        return
    cursor = connection.cursor()
    try:
        cursor.execute("CREATE DATABASE IF NOT EXISTS `ecommerce`")
        cursor.execute("USE `ecommerce`")
    finally:
        cursor.close()


def ensure_schema(connection):
    global _schema_initialized
    _ensure_selected_database(connection)
    if _schema_initialized:
        return

    with _init_lock:
        if _schema_initialized:
            return
        cursor = connection.cursor()
        try:
            cursor.execute(PRODUCTS_TABLE_SQL)
            cursor.execute("SHOW COLUMNS FROM products")
            existing_cols = {row[0] for row in cursor.fetchall()}
            if "category" not in existing_cols:
                cursor.execute(
                    "ALTER TABLE products ADD COLUMN category VARCHAR(100) NOT NULL DEFAULT 'General'"
                )
            if "stock" not in existing_cols:
                cursor.execute(
                    "ALTER TABLE products ADD COLUMN stock INT NOT NULL DEFAULT 10"
                )
            cursor.execute(ORDERS_TABLE_SQL)
            connection.commit()
            _schema_initialized = True
        finally:
            cursor.close()


def validate_product_payload(data):
    if not isinstance(data, dict):
        return None, None, None, None, "Request body must be valid JSON object"

    name = data.get("name")
    price_raw = data.get("price")
    category_raw = data.get("category", "General")
    stock_raw = data.get("stock", 10)

    if not isinstance(name, str) or not name.strip():
        return None, None, None, None, "'name' must be a non-empty string"
    name = name.strip()
    if len(name) > 255:
        return None, None, None, None, "'name' must be at most 255 characters"

    if price_raw is None or isinstance(price_raw, bool):
        return None, None, None, None, "'price' must be a non-negative number"
    try:
        price = Decimal(str(price_raw))
    except (InvalidOperation, ValueError):
        return None, None, None, None, "'price' must be a valid number"
    if not price.is_finite() or price < 0:
        return None, None, None, None, "'price' must be a non-negative number"

    if category_raw is None:
        category = "General"
    elif not isinstance(category_raw, str) or not category_raw.strip():
        return None, None, None, None, "'category' must be a non-empty string"
    else:
        category = category_raw.strip()
    if len(category) > 100:
        return None, None, None, None, "'category' must be at most 100 characters"

    if isinstance(stock_raw, bool):
        return None, None, None, None, "'stock' must be a non-negative integer"
    try:
        stock = int(stock_raw)
    except (TypeError, ValueError):
        return None, None, None, None, "'stock' must be a non-negative integer"
    if stock < 0:
        return None, None, None, None, "'stock' must be a non-negative integer"

    return name, price.quantize(Decimal("0.01")), category, stock, None


@app.route("/")
def home():
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    if best == "application/json" and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]:
        return jsonify({
            "message": "Python E-Commerce API is running"
        })
    return render_template("index.html")


@app.route("/db-test")
def db_test():
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        if connection.is_connected():
            cursor = connection.cursor()
            cursor.execute("SELECT DATABASE(), VERSION()")
            db_name, db_version = cursor.fetchone()
            return jsonify({
                "status": "success",
                "message": "MySQL connection successful",
                "database": db_name,
                "version": db_version,
            })
        return jsonify({
            "status": "error",
            "message": "MySQL connection failed"
        }), 503
    except MySQLError as err:
        app.logger.exception("Database test failed")
        return jsonify({
            "status": "error",
            "message": "MySQL connection failed",
            "code": err.errno,
            "details": err.msg,
        }), 503
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/health")
def health():
    connection = None
    try:
        connection = get_db_connection()
        if connection.is_connected():
            return jsonify({
                "status": "healthy",
                "database": "connected"
            }), 200
        return jsonify({
            "status": "unhealthy",
            "database": "disconnected"
        }), 503
    except Exception:
        app.logger.exception("Health check failed")
        return jsonify({
            "status": "unhealthy",
            "database": "disconnected"
        }), 503
    finally:
        if connection and connection.is_connected():
            connection.close()


@app.route("/products")
def products():
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT id, name, price, category, stock FROM products")
        rows = cursor.fetchall()
        return jsonify(rows), 200
    except MySQLError as err:
        app.logger.exception("Failed to fetch products")
        return jsonify({
            "error": "Database error while fetching products",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/products", methods=["POST"])
def add_product():
    data = request.get_json(silent=True)
    name, price, category, stock, error = validate_product_payload(data)
    if error:
        return jsonify({"error": error}), 400

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO products (name, price, category, stock) VALUES (%s, %s, %s, %s)",
            (name, price, category, stock),
        )
        connection.commit()
        return jsonify({
            "message": "Product added successfully",
            "id": cursor.lastrowid
        }), 201
    except MySQLError as err:
        app.logger.exception("Failed to add product")
        return jsonify({
            "error": "Database error while adding product",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/products/<int:product_id>", methods=["PUT"])
def update_product(product_id):
    data = request.get_json(silent=True)
    name, price, category, stock, error = validate_product_payload(data)
    if error:
        return jsonify({"error": error}), 400

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE products
            SET name = %s, price = %s, category = %s, stock = %s
            WHERE id = %s
            """,
            (name, price, category, stock, product_id),
        )
        connection.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Product not found"}), 404
        return jsonify({
            "message": "Product updated successfully"
        }), 200
    except MySQLError as err:
        app.logger.exception("Failed to update product %s", product_id)
        return jsonify({
            "error": "Database error while updating product",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor()
        cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
        connection.commit()
        if cursor.rowcount == 0:
            return jsonify({"error": "Product not found"}), 404
        return jsonify({
            "message": "Product deleted successfully"
        }), 200
    except MySQLError as err:
        app.logger.exception("Failed to delete product %s", product_id)
        return jsonify({
            "error": "Database error while deleting product",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/orders")
def list_orders():
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, customer_name, items_json, total_amount, created_at FROM orders ORDER BY id DESC LIMIT 50"
        )
        rows = cursor.fetchall()
        for row in rows:
            row["items"] = json.loads(row.pop("items_json"))
            if row.get("created_at"):
                row["created_at"] = row["created_at"].isoformat()
        return jsonify(rows), 200
    except MySQLError as err:
        app.logger.exception("Failed to fetch orders")
        return jsonify({
            "error": "Database error while fetching orders",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/orders", methods=["POST"])
def create_order():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be valid JSON object"}), 400

    customer_name = data.get("customer_name")
    items = data.get("items")
    if not isinstance(customer_name, str) or not customer_name.strip():
        return jsonify({"error": "'customer_name' must be a non-empty string"}), 400
    customer_name = customer_name.strip()[:255]

    if not isinstance(items, list) or not items:
        return jsonify({"error": "'items' must be a non-empty list"}), 400

    aggregated = {}
    for item in items:
        if not isinstance(item, dict):
            return jsonify({"error": "Each item must be an object"}), 400
        pid = item.get("product_id")
        qty = item.get("quantity")
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            return jsonify({"error": "Each item must have a valid positive 'product_id'"}), 400
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            return jsonify({"error": "Each item must have a valid positive 'quantity'"}), 400
        aggregated[pid] = aggregated.get(pid, 0) + qty

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor(dictionary=True)

        total = Decimal("0.00")
        order_items = []

        for pid, qty in aggregated.items():
            cursor.execute(
                "SELECT id, name, price, stock FROM products WHERE id = %s FOR UPDATE",
                (pid,),
            )
            product = cursor.fetchone()
            if not product:
                connection.rollback()
                return jsonify({"error": f"Product #{pid} not found"}), 404
            if int(product["stock"]) < qty:
                connection.rollback()
                return jsonify({
                    "error": f"Insufficient stock for '{product['name']}' (available: {product['stock']})"
                }), 409

            unit_price = Decimal(str(product["price"]))
            line_total = (unit_price * qty).quantize(Decimal("0.01"))
            total += line_total
            order_items.append({
                "product_id": pid,
                "name": product["name"],
                "quantity": qty,
                "unit_price": str(unit_price),
                "line_total": str(line_total),
            })

        for item in order_items:
            cursor.execute(
                "UPDATE products SET stock = stock - %s WHERE id = %s",
                (item["quantity"], item["product_id"]),
            )

        cursor.execute(
            "INSERT INTO orders (customer_name, items_json, total_amount) VALUES (%s, %s, %s)",
            (customer_name, json.dumps(order_items), total.quantize(Decimal("0.01"))),
        )
        order_id = cursor.lastrowid
        connection.commit()

        return jsonify({
            "message": "Order placed successfully",
            "id": order_id,
            "total_amount": str(total.quantize(Decimal("0.01"))),
            "items": order_items,
        }), 201
    except MySQLError as err:
        if connection:
            connection.rollback()
        app.logger.exception("Failed to place order")
        return jsonify({
            "error": "Database error while placing order",
            "code": err.errno,
            "details": err.msg,
        }), 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
