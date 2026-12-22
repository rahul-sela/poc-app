"""MySQL database helper module using PyMySQL."""

from __future__ import annotations

import platform
import socket
import ssl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from config import Config

VALID_STATUSES = ("pending", "in_progress", "done")
VALID_PRIORITIES = ("low", "medium", "high")


class DatabaseError(Exception):
    """Raised when a MySQL connection or query fails."""

    def __init__(self, message: str, hint: str = "", code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.code = code


def _build_ssl_options(config: Config) -> dict[str, Any] | None:
    if config.db_ssl_ca:
        return {"ca": config.db_ssl_ca}
    if config.db_ssl_require:
        return {"ssl": ssl.create_default_context()}
    return None


def _hint_for_mysql_error(code: int | None, message: str, config: Config) -> str:
    lower = message.lower()
    if "cryptography" in lower:
        return (
            "Install cryptography in your virtualenv: "
            "pip install -r requirements.txt (required for MySQL 8 caching_sha2_password)."
        )
    if code == 1045:
        return (
            f"Access denied for '{config.db_user}'. Verify DB_PASSWORD and confirm the MySQL "
            "user host matches your App VM IP (e.g. '127.0.0.1' for Scenario 1 or the App VM "
            "internal IP for Scenario 2)."
        )
    if code == 1049:
        return (
            f"Database '{config.db_name}' does not exist. Run CREATE DATABASE {config.db_name}; "
            "or execute scripts/setup_mysql.sql."
        )
    if code == 1142:
        return (
            f"Permission denied for '{config.db_user}' on this SQL command. "
            "Run schema.sql as MySQL root/admin, or grant the needed privilege on "
            f"{config.db_name}.*."
        )
    if code == 1146:
        return (
            "Connected to MySQL, but table 'tasks' does not exist. "
            "Run scripts/setup_mysql.sql or: python3 scripts/init_db.py"
        )
    if code == 1130:
        return (
            "This App VM host is not allowed to connect to MySQL. Create a user scoped to "
            "this VM's internal IP and run FLUSH PRIVILEGES;."
        )
    if code in (2003, 2006, 2013) or "timed out" in lower or "refused" in lower:
        return (
            f"Cannot reach MySQL at {config.db_host}:{config.db_port}. Check: (1) MySQL service "
            "is running, (2) mysqld.cnf bind-address allows remote connections, (3) GCP VPC "
            "firewall allows TCP 3306 from this App VM, and (4) Cloud SQL IP / Auth Proxy is up."
        )
    return "Inspect MySQL status, .env values, and server logs for details."


def _wrap_pymysql_error(exc: Exception, config: Config) -> DatabaseError:
    if isinstance(exc, pymysql.MySQLError):
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
        detail = exc.args[1] if len(exc.args) > 1 else str(exc)
        return DatabaseError(
            message=f"MySQL error ({code}): {detail}" if code else f"MySQL error: {detail}",
            hint=_hint_for_mysql_error(code, str(detail), config),
            code=code,
        )
    return DatabaseError(
        message=str(exc),
        hint=_hint_for_mysql_error(None, str(exc), config),
    )


def get_connection(config: Config) -> pymysql.connections.Connection:
    """Open a new PyMySQL connection using the provided configuration."""
    kwargs: dict[str, Any] = {
        "host": config.db_host,
        "port": config.db_port,
        "user": config.db_user,
        "password": config.db_password,
        "database": config.db_name,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "connect_timeout": config.db_connect_timeout,
        "read_timeout": 10,
        "write_timeout": 10,
        "autocommit": False,
    }
    ssl_opts = _build_ssl_options(config)
    if ssl_opts:
        kwargs["ssl"] = ssl_opts.get("ssl", ssl_opts)

    try:
        return pymysql.connect(**kwargs)
    except Exception as exc:
        raise _wrap_pymysql_error(exc, config) from exc


@contextmanager
def db_cursor(config: Config, commit: bool = False) -> Iterator[DictCursor]:
    """Yield a dictionary cursor and cleanly commit/rollback and close the connection."""
    conn = get_connection(config)
    try:
        with conn.cursor() as cursor:
            yield cursor
        if commit:
            conn.commit()
    except DatabaseError:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise _wrap_pymysql_error(exc, config) from exc
    finally:
        conn.close()


def get_diagnostics(config: Config) -> dict[str, Any]:
    """Return live app + MySQL diagnostic metadata for UI and /health checks."""
    app_info = {
        "scenario_label": config.scenario_label,
        "app_hostname": socket.gethostname(),
        "python_version": platform.python_version(),
        "platform": platform.platform(terse=True),
        "db_host": config.db_host,
        "db_port": config.db_port,
        "db_name": config.db_name,
        "db_user": config.db_user,
    }
    start = time.perf_counter()
    try:
        with db_cursor(config) as cursor:
            cursor.execute(
                """
                SELECT
                    VERSION() AS mysql_version,
                    @@hostname AS mysql_hostname,
                    CURRENT_USER() AS authenticated_user,
                    DATABASE() AS current_database,
                    NOW() AS server_time
                """
            )
            server = cursor.fetchone() or {}

            cursor.execute("SHOW STATUS LIKE 'Ssl_cipher'")
            ssl_row = cursor.fetchone() or {}
            ssl_cipher = ssl_row.get("Value") or ""

            cursor.execute("SELECT 1 AS ok")
            cursor.fetchone()

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            **app_info,
            "connected": True,
            "latency_ms": latency_ms,
            "mysql_version": server.get("mysql_version", "unknown"),
            "mysql_hostname": server.get("mysql_hostname", "unknown"),
            "current_user": server.get("authenticated_user", "unknown"),
            "current_database": server.get("current_database", config.db_name),
            "server_time": str(server.get("server_time", "")),
            "ssl_cipher": ssl_cipher or "None (unencrypted)",
            "error": None,
            "hint": None,
        }
    except DatabaseError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            **app_info,
            "connected": False,
            "latency_ms": latency_ms,
            "error": exc.message,
            "hint": exc.hint,
        }


def list_tasks(config: Config, status_filter: str | None = None) -> list[dict[str, Any]]:
    """Fetch tasks from MySQL, optionally filtered by status."""
    query = (
        "SELECT id, title, description, status, priority, source_host, "
        "created_at, updated_at FROM tasks"
    )
    params: list[Any] = []
    if status_filter and status_filter in VALID_STATUSES:
        query += " WHERE status = %s"
        params.append(status_filter)
    query += " ORDER BY id DESC"

    with db_cursor(config) as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [serialize_task(row) for row in rows]


def get_task_counts(config: Config) -> dict[str, int]:
    """Return task counts grouped by status plus total."""
    counts = {"total": 0, "pending": 0, "in_progress": 0, "done": 0}
    with db_cursor(config) as cursor:
        cursor.execute("SELECT status, COUNT(*) AS cnt FROM tasks GROUP BY status")
        for row in cursor.fetchall():
            status = row["status"]
            cnt = int(row["cnt"])
            if status in counts:
                counts[status] = cnt
            counts["total"] += cnt
    return counts


def create_task(
    config: Config,
    title: str,
    description: str = "",
    status: str = "pending",
    priority: str = "medium",
) -> dict[str, Any]:
    """Insert a new task and return the stored record."""
    source_host = socket.gethostname()
    with db_cursor(config, commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO tasks (title, description, status, priority, source_host)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (title, description or None, status, priority, source_host),
        )
        new_id = cursor.lastrowid
        cursor.execute(
            """
            SELECT id, title, description, status, priority, source_host,
                   created_at, updated_at
            FROM tasks WHERE id = %s
            """,
            (new_id,),
        )
        row = cursor.fetchone()
    return serialize_task(row) if row else {"id": new_id}


def update_task(
    config: Config,
    task_id: int,
    *,
    title: str | None = None,
    description: str | None = None,
    status: str | None = None,
    priority: str | None = None,
) -> dict[str, Any] | None:
    """Update allowed fields on a task. Returns None if task_id does not exist."""
    updates: list[str] = []
    params: list[Any] = []

    if title is not None:
        updates.append("title = %s")
        params.append(title)
    if description is not None:
        updates.append("description = %s")
        params.append(description or None)
    if status is not None:
        updates.append("status = %s")
        params.append(status)
    if priority is not None:
        updates.append("priority = %s")
        params.append(priority)

    if not updates:
        return None

    params.append(task_id)
    with db_cursor(config, commit=True) as cursor:
        cursor.execute(
            f"UPDATE tasks SET {', '.join(updates)} WHERE id = %s",
            params,
        )
        cursor.execute(
            """
            SELECT id, title, description, status, priority, source_host,
                   created_at, updated_at
            FROM tasks WHERE id = %s
            """,
            (task_id,),
        )
        row = cursor.fetchone()
    return serialize_task(row) if row else None


def delete_task(config: Config, task_id: int) -> bool:
    """Delete a task by id. Returns True if a row was removed."""
    with db_cursor(config, commit=True) as cursor:
        affected = cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    return affected > 0


def serialize_task(row: dict[str, Any]) -> dict[str, Any]:
    """Convert datetime columns to ISO-like strings for JSON/template output."""
    result = dict(row)
    for key in ("created_at", "updated_at"):
        val = result.get(key)
        if hasattr(val, "strftime"):
            result[key] = val.strftime("%Y-%m-%d %H:%M:%S")
    return result
