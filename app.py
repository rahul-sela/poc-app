"""Flask web application & REST API for the GCP + MySQL POC."""

from __future__ import annotations

from typing import Any

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for

import db
from config import Config


def _validate_task_payload(
    title: str | None,
    description: str | None,
    status: str | None,
    priority: str | None,
    *,
    require_title: bool,
) -> tuple[dict[str, str], str | None]:
    cleaned: dict[str, str] = {}
    if title is not None or require_title:
        val = (title or "").strip()
        if not val:
            return {}, "Title is required."
        if len(val) > 120:
            return {}, "Title must be 120 characters or fewer."
        cleaned["title"] = val

    if description is not None:
        desc = description.strip()
        if len(desc) > 2000:
            return {}, "Description must be 2000 characters or fewer."
        cleaned["description"] = desc

    if status is not None:
        st = status.strip().lower()
        if st not in db.VALID_STATUSES:
            return {}, f"Status must be one of: {', '.join(db.VALID_STATUSES)}."
        cleaned["status"] = st

    if priority is not None:
        pr = priority.strip().lower()
        if pr not in db.VALID_PRIORITIES:
            return {}, f"Priority must be one of: {', '.join(db.VALID_PRIORITIES)}."
        cleaned["priority"] = pr

    return cleaned, None


def create_app(config: Config | None = None) -> Flask:
    """Application factory (used by Gunicorn, local runner, and pytest)."""
    cfg = config or Config.from_env()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = cfg.secret_key
    app.config["POC_CONFIG"] = cfg

    def current_config() -> Config:
        return app.config["POC_CONFIG"]

    @app.get("/")
    def index() -> tuple[str, int] | str:
        c = current_config()
        status_filter = request.args.get("status", "all").strip().lower()
        active_filter = status_filter if status_filter in db.VALID_STATUSES else "all"

        diag = db.get_diagnostics(c)
        tasks: list[dict[str, Any]] = []
        counts = {"total": 0, "pending": 0, "in_progress": 0, "done": 0}
        table_error: dict[str, str] | None = None
        http_status = 200 if diag["connected"] else 503

        if diag["connected"]:
            try:
                tasks = db.list_tasks(
                    c, status_filter=None if active_filter == "all" else active_filter
                )
                counts = db.get_task_counts(c)
            except db.DatabaseError as exc:
                table_error = {"message": exc.message, "hint": exc.hint}
                http_status = 503

        return (
            render_template(
                "index.html",
                diag=diag,
                tasks=tasks,
                counts=counts,
                active_filter=active_filter,
                table_error=table_error,
                statuses=db.VALID_STATUSES,
                priorities=db.VALID_PRIORITIES,
            ),
            http_status,
        )

    @app.post("/tasks")
    def create_task_form() -> Any:
        c = current_config()
        cleaned, err = _validate_task_payload(
            title=request.form.get("title"),
            description=request.form.get("description", ""),
            status=request.form.get("status", "pending"),
            priority=request.form.get("priority", "medium"),
            require_title=True,
        )
        if err:
            flash(err, "error")
            return redirect(url_for("index"))

        try:
            task = db.create_task(c, **cleaned)
            flash(f"Created task #{task['id']}: {cleaned['title']}", "success")
        except db.DatabaseError as exc:
            flash(f"{exc.message} {exc.hint}".strip(), "error")
        return redirect(url_for("index"))

    @app.post("/tasks/<int:task_id>/status")
    def update_task_status_form(task_id: int) -> Any:
        c = current_config()
        status = request.form.get("status", "").strip().lower()
        if status not in db.VALID_STATUSES:
            flash("Invalid status selected.", "error")
            return redirect(url_for("index"))

        try:
            updated = db.update_task(c, task_id, status=status)
            if updated:
                flash(f"Updated task #{task_id} to '{status}'.", "success")
            else:
                flash(f"Task #{task_id} was not found.", "error")
        except db.DatabaseError as exc:
            flash(f"{exc.message} {exc.hint}".strip(), "error")
        return redirect(url_for("index"))

    @app.post("/tasks/<int:task_id>/delete")
    def delete_task_form(task_id: int) -> Any:
        c = current_config()
        try:
            if db.delete_task(c, task_id):
                flash(f"Deleted task #{task_id}.", "success")
            else:
                flash(f"Task #{task_id} was not found.", "error")
        except db.DatabaseError as exc:
            flash(f"{exc.message} {exc.hint}".strip(), "error")
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # JSON Health, Diagnostics & REST API Endpoints (for curl/monitoring)
    # ------------------------------------------------------------------

    @app.get("/health")
    def health() -> Any:
        diag = db.get_diagnostics(current_config())
        status_code = 200 if diag["connected"] else 503
        return jsonify({"status": "ok" if diag["connected"] else "error", **diag}), status_code

    @app.get("/api/info")
    def api_info() -> Any:
        diag = db.get_diagnostics(current_config())
        return jsonify(diag), (200 if diag["connected"] else 503)

    @app.get("/api/tasks")
    def api_list_tasks() -> Any:
        status_filter = request.args.get("status")
        if status_filter and status_filter not in db.VALID_STATUSES:
            return (
                jsonify({"error": f"Invalid status. Use one of: {', '.join(db.VALID_STATUSES)}"}),
                400,
            )
        try:
            tasks = db.list_tasks(current_config(), status_filter=status_filter)
            return jsonify({"count": len(tasks), "tasks": tasks})
        except db.DatabaseError as exc:
            return jsonify({"error": exc.message, "hint": exc.hint}), 503

    @app.post("/api/tasks")
    def api_create_task() -> Any:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON."}), 400

        cleaned, err = _validate_task_payload(
            title=payload.get("title"),
            description=payload.get("description", ""),
            status=payload.get("status", "pending"),
            priority=payload.get("priority", "medium"),
            require_title=True,
        )
        if err:
            return jsonify({"error": err}), 400

        try:
            task = db.create_task(current_config(), **cleaned)
            return jsonify(task), 201
        except db.DatabaseError as exc:
            return jsonify({"error": exc.message, "hint": exc.hint}), 503

    @app.patch("/api/tasks/<int:task_id>")
    def api_update_task(task_id: int) -> Any:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON."}), 400

        allowed = {k: payload[k] for k in ("title", "description", "status", "priority") if k in payload}
        if not allowed:
            return (
                jsonify({"error": "Provide at least one of: title, description, status, priority."}),
                400,
            )

        cleaned, err = _validate_task_payload(
            title=allowed.get("title"),
            description=allowed.get("description"),
            status=allowed.get("status"),
            priority=allowed.get("priority"),
            require_title=False,
        )
        if err:
            return jsonify({"error": err}), 400

        try:
            updated = db.update_task(current_config(), task_id, **cleaned)
            if not updated:
                return jsonify({"error": f"Task #{task_id} not found."}), 404
            return jsonify(updated)
        except db.DatabaseError as exc:
            return jsonify({"error": exc.message, "hint": exc.hint}), 503

    @app.delete("/api/tasks/<int:task_id>")
    def api_delete_task(task_id: int) -> Any:
        try:
            if not db.delete_task(current_config(), task_id):
                return jsonify({"error": f"Task #{task_id} not found."}), 404
            return jsonify({"deleted": True, "id": task_id})
        except db.DatabaseError as exc:
            return jsonify({"error": exc.message, "hint": exc.hint}), 503

    return app


app = create_app()

if __name__ == "__main__":
    cfg = Config.from_env()
    app.run(host=cfg.app_host, port=cfg.app_port, debug=cfg.flask_debug)
