"""Environment-based configuration for the GCP + MySQL POC application."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, name: str) -> int:
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {value!r}") from exc


@dataclass(frozen=True)
class Config:
    """Immutable application and database configuration."""

    scenario_label: str
    app_host: str
    app_port: int
    flask_debug: bool
    secret_key: str

    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    db_connect_timeout: int
    db_ssl_ca: str
    db_ssl_require: bool

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables (and optional .env file)."""
        return cls(
            scenario_label=os.getenv("SCENARIO_LABEL", "Unlabeled POC Environment").strip()
            or "Unlabeled POC Environment",
            app_host=os.getenv("APP_HOST", "0.0.0.0").strip() or "0.0.0.0",
            app_port=_parse_int(os.getenv("APP_PORT"), 5000, "APP_PORT"),
            flask_debug=_parse_bool(os.getenv("FLASK_DEBUG"), default=False),
            secret_key=os.getenv("SECRET_KEY") or secrets.token_hex(32),
            db_host=os.getenv("DB_HOST", "127.0.0.1").strip() or "127.0.0.1",
            db_port=_parse_int(os.getenv("DB_PORT"), 3306, "DB_PORT"),
            db_name=os.getenv("DB_NAME", "poc_app_db").strip() or "poc_app_db",
            db_user=os.getenv("DB_USER", "poc_user").strip() or "poc_user",
            db_password=os.getenv("DB_PASSWORD", ""),
            db_connect_timeout=_parse_int(
                os.getenv("DB_CONNECT_TIMEOUT"), 5, "DB_CONNECT_TIMEOUT"
            ),
            db_ssl_ca=os.getenv("DB_SSL_CA", "").strip(),
            db_ssl_require=_parse_bool(os.getenv("DB_SSL_REQUIRE"), default=False),
        )
