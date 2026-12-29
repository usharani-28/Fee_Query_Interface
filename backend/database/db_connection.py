"""Database connection helpers: SQLAlchemy engine/session plus psycopg helpers."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def get_dsn(app=None) -> str:
    """Return a plain libpq DSN for the active database (psycopg 3)."""
    from flask import current_app

    target_app = app or current_app
    uri = target_app.config["SQLALCHEMY_DATABASE_URI"]
    return uri.replace("postgresql+psycopg://", "postgresql://", 1)


@contextmanager
def raw_connection(app=None) -> Iterator[psycopg.Connection]:
    """Short-lived autocommit psycopg connection (used for DDL / health)."""
    conn = psycopg.connect(get_dsn(app), connect_timeout=5, autocommit=True)
    try:
        yield conn
    finally:
        conn.close()


def check_connection(app=None) -> bool:
    try:
        with raw_connection(app) as conn:
            return conn.execute("SELECT 1").fetchone()[0] == 1
    except Exception:
        return False


def run_sql_file(path: str | Path, app=None) -> None:
    """Execute a .sql file statement block using psycopg (autocommit)."""
    sql = Path(path).read_text(encoding="utf-8")
    with raw_connection(app) as conn:
        conn.execute(sql)


def reset_database_schema(app=None) -> None:
    """Drop and recreate the public schema. Used by tests and explicit --reset."""
    with raw_connection(app) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;")


def init_database_schema(app, schema_path: str | Path | None = None) -> None:
    from backend.config import Config

    sql_path = Path(schema_path) if schema_path else Config.DATABASE_DIR / "schema.sql"
    run_sql_file(sql_path, app)
