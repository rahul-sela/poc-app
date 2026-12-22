# GCP + MySQL POC — Task Tracker App

A clean Flask + PyMySQL web application built for a three-part Google Cloud Platform (GCP) Proof of Concept:

1. **Scenario 1 — Single VM**: Flask app and MySQL installed on the same GCP Compute Engine VM (`127.0.0.1`).
2. **Scenario 2 — Two VMs**: Flask app on one VM connecting over VPC internal IP to MySQL on a second VM.
3. **Scenario 3 — Cloud SQL**: Flask app on a VM connecting to managed **Google Cloud SQL for MySQL** (Private IP or Cloud SQL Auth Proxy).

See **[GCP_MySQL_POC_Instructions.pdf](GCP_MySQL_POC_Instructions.pdf)** for the concise intern assignment brief: target architecture diagrams, MySQL 8 setup SQL commands, advanced Cloud SQL setup (Private Services Access & Auth Proxy v2), non-obvious gotchas, deliverables checklist, and cleanup reminder.

## Project Structure

- `app.py` — Flask web UI + REST API (`/`, `/health`, `/api/info`, `/api/tasks`)
- `config.py` — Environment-variable configuration loader (reads `.env`)
- `db.py` — PyMySQL connection helper, diagnostics, and parameterized CRUD queries
- `schema.sql` — Idempotent `tasks` table DDL
- `scripts/setup_mysql.sql` — Complete MySQL database, user, grants, table, and sample data SQL script
- `scripts/init_db.py` — One-command connectivity checker and schema/seed initializer
- `templates/index.html` & `static/style.css` — Self-contained dashboard UI (no external CDNs)
- `tests/test_app.py` — Automated pytest suite (runs without a live MySQL server)

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your scenario's DB_HOST, DB_USER, DB_PASSWORD, and SCENARIO_LABEL

# Verify connectivity and create table (+ optional sample rows)
python3 scripts/init_db.py --seed

# Run for quick testing
python3 app.py

# Or run with Gunicorn (recommended on GCP VMs)
gunicorn -w 2 -b 0.0.0.0:5000 "app:app"
```
