from decimal import Decimal
import json
from pathlib import Path
import sys
from unittest.mock import MagicMock

import pytest
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as ecommerce_app


@pytest.fixture
def client():
    ecommerce_app.app.config["TESTING"] = True
    ecommerce_app._schema_initialized = True
    with ecommerce_app.app.test_client() as test_client:
        yield test_client


def _login_session(test_client):
    with test_client.session_transaction() as sess:
        sess["user_id"] = 1
        sess["username"] = "admin"
        sess["role"] = "admin"


def test_home_renders_html_for_browser(client):
    res = client.get("/", headers={"Accept": "text/html"})
    assert res.status_code == 200
    assert b"NovaKart" in res.data


def test_home_returns_json_for_api_client(client):
    res = client.get("/", headers={"Accept": "application/json"})
    assert res.status_code == 200
    assert res.get_json()["message"] == "NovaKart E-Commerce API is running"


def test_health_ok(client, monkeypatch):
    conn = MagicMock()
    conn.is_connected.return_value = True
    monkeypatch.setattr(ecommerce_app, "get_db_connection", lambda: conn)

    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json() == {"status": "healthy", "database": "connected"}


def test_protected_routes_require_login(client):
    assert client.post("/products", json={"name": "Test", "price": 10}).status_code == 401
    assert client.get("/orders").status_code == 401
    assert client.get("/auth/me").status_code == 401


def test_login_and_me_flow(client, monkeypatch):
    conn = MagicMock()
    conn.is_connected.return_value = True
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1,
        "username": "admin",
        "password_hash": generate_password_hash("admin123"),
        "role": "admin",
    }
    conn.cursor.return_value = cursor
    monkeypatch.setattr(ecommerce_app, "get_db_connection", lambda: conn)
    monkeypatch.setenv("MYSQL_DATABASE", "test")

    bad = client.post("/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    ok = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert ok.status_code == 200
    assert ok.get_json()["username"] == "admin"

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.get_json()["authenticated"] is True


def test_add_product_validation_errors(client):
    _login_session(client)
    res = client.post("/products", json={"name": "   ", "price": 100})
    assert res.status_code == 400

    res = client.post("/products", json={"name": "Mouse", "price": -5})
    assert res.status_code == 400

    res = client.post("/products", json={"name": "Mouse", "price": 100, "stock": -1})
    assert res.status_code == 400


def test_create_order_insufficient_stock(client, monkeypatch):
    _login_session(client)
    conn = MagicMock()
    conn.is_connected.return_value = True
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1,
        "name": "Keyboard",
        "price": Decimal("2499.00"),
        "stock": 1,
    }
    conn.cursor.return_value = cursor
    monkeypatch.setattr(ecommerce_app, "get_db_connection", lambda: conn)
    monkeypatch.setenv("MYSQL_DATABASE", "test")

    res = client.post(
        "/orders",
        json={"customer_name": "Amit", "items": [{"product_id": 1, "quantity": 5}]},
    )
    assert res.status_code == 409
    assert "Insufficient stock" in res.get_json()["error"]
    conn.rollback.assert_called_once()


def test_create_order_success(client, monkeypatch):
    _login_session(client)
    conn = MagicMock()
    conn.is_connected.return_value = True
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 1,
        "name": "Keyboard",
        "price": Decimal("2499.00"),
        "stock": 5,
    }
    cursor.lastrowid = 42
    conn.cursor.return_value = cursor
    monkeypatch.setattr(ecommerce_app, "get_db_connection", lambda: conn)
    monkeypatch.setenv("MYSQL_DATABASE", "test")

    res = client.post(
        "/orders",
        json={"customer_name": "Amit", "items": [{"product_id": 1, "quantity": 2}]},
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["id"] == 42
    assert body["total_amount"] == "4998.00"
    assert json.loads(json.dumps(body["items"]))[0]["quantity"] == 2
    conn.commit.assert_called_once()
