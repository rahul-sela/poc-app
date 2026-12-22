#!/usr/bin/env python3
"""Verify MySQL connectivity and optionally initialize schema.sql + seed data.

Usage:
    python3 scripts/init_db.py --check   # Connectivity check only (works with least-privilege user)
    python3 scripts/init_db.py           # Test connection & apply schema.sql (needs CREATE if table missing)
    python3 scripts/init_db.py --seed    # Also insert 3 sample tasks if table is empty
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import db
from config import Config

SEED_TASKS = [
    (
        "Verify MySQL connectivity",
        "Confirm the Flask app connects to MySQL and reads server metadata.",
        "done",
        "high",
        "init-script",
    ),
    (
        "Test CRUD operations",
        "Create, update status, and delete a task using the web UI and curl.",
        "in_progress",
        "medium",
        "init-script",
    ),
    (
        "Capture POC screenshots",
        "Record dashboard UI, /health JSON, and MySQL table contents.",
        "pending",
        "low",
        "init-script",
    ),
]


def _run_schema(config: Config) -> None:
    schema_path = ROOT_DIR / "schema.sql"
    raw_lines = [
        line
        for line in schema_path.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("--")
    ]
    cleaned_sql = "\n".join(raw_lines)
    statements = [stmt.strip() for stmt in cleaned_sql.split(";") if stmt.strip()]

    with db.db_cursor(config, commit=True) as cursor:
        for stmt in statements:
            cursor.execute(stmt)


def _seed_if_empty(config: Config) -> int:
    with db.db_cursor(config, commit=True) as cursor:
        cursor.execute("SELECT COUNT(*) AS cnt FROM tasks")
        existing = int((cursor.fetchone() or {"cnt": 0})["cnt"])
        if existing > 0:
            return 0
        cursor.executemany(
            """
            INSERT INTO tasks (title, description, status, priority, source_host)
            VALUES (%s, %s, %s, %s, %s)
            """,
            SEED_TASKS,
        )
        return len(SEED_TASKS)


def main() -> int:
    parser = argparse.ArgumentParser(description="Test MySQL connectivity and initialize schema.")
    parser.add_argument("--seed", action="store_true", help="Insert sample rows if table is empty.")
    parser.add_argument(
        "--check", action="store_true", help="Only check connectivity; do not execute schema.sql."
    )
    args = parser.parse_args()

    config = Config.from_env()
    print(f"Scenario : {config.scenario_label}")
    print(f"Target   : {config.db_user}@{config.db_host}:{config.db_port}/{config.db_name}")

    diag = db.get_diagnostics(config)
    if not diag["connected"]:
        print(f"\n[FAIL] {diag['error']}")
        if diag.get("hint"):
            print(f"[HINT] {diag['hint']}")
        return 1

    print("\n[OK] Connected to MySQL!")
    print(f"     MySQL Version  : {diag['mysql_version']}")
    print(f"     MySQL Hostname : {diag['mysql_hostname']}")
    print(f"     Current User   : {diag['current_user']}")
    print(f"     Active DB      : {diag['current_database']}")
    print(f"     SSL Cipher     : {diag['ssl_cipher']}")
    print(f"     Latency        : {diag['latency_ms']} ms")

    if args.check:
        return 0

    try:
        _run_schema(config)
        print("[OK] schema.sql applied successfully.")
        if args.seed:
            inserted = _seed_if_empty(config)
            if inserted:
                print(f"[OK] Inserted {inserted} sample tasks.")
            else:
                print("[INFO] Table 'tasks' already contains data; skipped seeding.")
    except db.DatabaseError as exc:
        print(f"\n[FAIL] {exc.message}")
        if exc.hint:
            print(f"[HINT] {exc.hint}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
