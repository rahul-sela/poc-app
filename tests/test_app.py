"""Unit tests for the GCP + MySQL POC Flask application (no live MySQL required)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db
from app import create_app
from config import Config


def _test_config() -> Config:
    return Config(
        scenario_label="Test Scenario",
        app_host="127.0.0.1",
        app_port=5000,
        flask_debug=False,
        secret_key="test-secret-key",
        db_host="10.0.0.5",
        db_port=3306,
        db_name="poc_app_db",
        db_user="poc_user",
        db_password="secret",
        db_connect_timeout=5,
        db_ssl_ca="",
        db_ssl_require=False,
    )


SAMPLE_DIAG_OK = {
    "scenario_label": "Test Scenario",
    "app_hostname": "poc-app-vm",
    "python_version": "3.12.0",
    "platform": "Linux",
    "db_host": "10.0.0.5",
    "db_port": 3306,
    "db_name": "poc_app_db",
    "db_user": "poc_user",
    "connected": True,
    "latency_ms": 2.4,
    "mysql_version": "8.0.39",
    "mysql_hostname": "poc-mysql-vm",
    "current_user": "poc_user@10.0.0.2",
    "current_database": "poc_app_db",
    "server_time": "2026-12-22 08:00:00",
    "ssl_cipher": "TLS_AES_256_GCM_SHA384",
    "error": None,
    "hint": None,
}

SAMPLE_DIAG_FAIL = {
    "scenario_label": "Test Scenario",
    "app_hostname": "poc-app-vm",
    "python_version": "3.12.0",
    "platform": "Linux",
    "db_host": "10.0.0.5",
    "db_port": 3306,
    "db_name": "poc_app_db",
    "db_user": "poc_user",
    "connected": False,
    "latency_ms": 5001.2,
    "error": "MySQL error (2003): Can't connect to MySQL server",
    "hint": "Check firewall rules for TCP 3306.",
}

SAMPLE_TASKS = [
    {
        "id": 1,
        "title": "Verify DB connection",
        "description": "Test Scenario 2 VM-to-VM link.",
        "status": "done",
        "priority": "high",
        "source_host": "poc-app-vm",
        "created_at": "2026-12-22 08:00:00",
        "updated_at": "2026-12-22 08:00:00",
    }
]


@pytest.fixture()
def client():
    app = create_app(_test_config())
    app.config["TESTING"] = True
    return app.test_client()


def test_health_ok(client):
    with patch("db.get_diagnostics", return_value=SAMPLE_DIAG_OK):
        resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert data["mysql_hostname"] == "poc-mysql-vm"


def test_health_disconnected_returns_503(client):
    with patch("db.get_diagnostics", return_value=SAMPLE_DIAG_FAIL):
        resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["status"] == "error"
    assert "firewall" in data["hint"].lower()


def test_index_renders_connected_and_separated_banner(client):
    counts = {"total": 1, "pending": 0, "in_progress": 0, "done": 1}
    with (
        patch("db.get_diagnostics", return_value=SAMPLE_DIAG_OK),
        patch("db.list_tasks", return_value=SAMPLE_TASKS),
        patch("db.get_task_counts", return_value=counts),
    ):
        resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "CONNECTED" in html
    assert "Separated topology detected" in html
    assert "Verify DB connection" in html


def test_index_renders_graceful_error_when_db_down(client):
    with patch("db.get_diagnostics", return_value=SAMPLE_DIAG_FAIL):
        resp = client.get("/")
    assert resp.status_code == 503
    html = resp.get_data(as_text=True)
    assert "DISCONNECTED" in html
    assert "Check firewall rules" in html


def test_api_list_tasks_and_invalid_filter(client):
    with patch("db.list_tasks", return_value=SAMPLE_TASKS):
        resp = client.get("/api/tasks?status=done")
    assert resp.status_code == 200
    assert resp.get_json()["count"] == 1

    bad = client.get("/api/tasks?status=unknown")
    assert bad.status_code == 400


def test_api_create_task_validation_and_success(client):
    assert client.post("/api/tasks", json={"title": "   "}).status_code == 400
    assert client.post("/api/tasks", json={"title": "X", "priority": "urgent"}).status_code == 400

    with patch("db.create_task", return_value=SAMPLE_TASKS[0]) as mock_create:
        resp = client.post(
            "/api/tasks",
            json={"title": "Verify DB connection", "status": "done", "priority": "high"},
        )
    assert resp.status_code == 201
    mock_create.assert_called_once()


def test_api_update_and_delete_task(client):
    with patch("db.update_task", return_value=SAMPLE_TASKS[0]):
        resp = client.patch("/api/tasks/1", json={"status": "done"})
    assert resp.status_code == 200

    with patch("db.update_task", return_value=None):
        resp = client.patch("/api/tasks/999", json={"status": "done"})
    assert resp.status_code == 404

    with patch("db.delete_task", return_value=True):
        assert client.delete("/api/tasks/1").status_code == 200

    with patch("db.delete_task", return_value=False):
        assert client.delete("/api/tasks/999").status_code == 404


def test_error_hints_cover_common_intern_mistakes():
    cfg = _test_config()
    err_1045 = db._hint_for_mysql_error(1045, "Access denied", cfg)
    assert "DB_PASSWORD" in err_1045

    err_2003 = db._hint_for_mysql_error(2003, "Can't connect", cfg)
    assert "bind-address" in err_2003
    assert "firewall" in err_2003

    err_1146 = db._hint_for_mysql_error(1146, "Table doesn't exist", cfg)
    assert "init_db.py" in err_1146

    err_crypto = db._hint_for_mysql_error(None, "'cryptography' package is required", cfg)
    assert "cryptography" in err_crypto
