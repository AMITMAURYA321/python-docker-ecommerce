from decimal import Decimal, InvalidOperation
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
    price DECIMAL(10, 2) NOT NULL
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
            connection.commit()
            _schema_initialized = True
        finally:
            cursor.close()


def validate_product_payload(data):
    if not isinstance(data, dict):
        return None, None, "Request body must be valid JSON object"

    name = data.get("name")
    price_raw = data.get("price")

    if not isinstance(name, str) or not name.strip():
        return None, None, "'name' must be a non-empty string"
    name = name.strip()
    if len(name) > 255:
        return None, None, "'name' must be at most 255 characters"

    if price_raw is None or isinstance(price_raw, bool):
        return None, None, "'price' must be a non-negative number"
    try:
        price = Decimal(str(price_raw))
    except (InvalidOperation, ValueError):
        return None, None, "'price' must be a valid number"
    if not price.is_finite() or price < 0:
        return None, None, "'price' must be a non-negative number"

    return name, price.quantize(Decimal("0.01")), None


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
        cursor.execute("SELECT id, name, price FROM products")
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
    name, price, error = validate_product_payload(data)
    if error:
        return jsonify({"error": error}), 400

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        ensure_schema(connection)
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO products (name, price) VALUES (%s, %s)",
            (name, price),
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
    name, price, error = validate_product_payload(data)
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
            SET name = %s, price = %s
            WHERE id = %s
            """,
            (name, price, product_id),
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


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
