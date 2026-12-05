from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Literal, Sequence
from urllib.parse import parse_qs, urlparse

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

DatabaseDialect = Literal["sqlite", "postgres"]

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres", "db"}
_pool_lock = threading.Lock()
_pools: dict[tuple[str, str | None, int | None], ConnectionPool] = {}


def _sqlite_dict_row_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


class DatabaseConnection:
    """Small dialect-aware database connection wrapper for SQLite and PostgreSQL."""

    def __init__(self, raw: sqlite3.Connection | psycopg.Connection[dict[str, Any]], dialect: DatabaseDialect):
        self.raw = raw
        self.dialect: DatabaseDialect = dialect

    def execute(self, query: str, params: Sequence[Any] = ()) -> Any:
        if params:
            return self.raw.execute(query, params)
        return self.raw.execute(query)

    def fetchone(self, query: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        return self.execute(query, params).fetchone()

    def fetchall(self, query: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return self.execute(query, params).fetchall()


def _resolve_ssl_mode(database_url: str, settings: Settings) -> str | None:
    """Determine PostgreSQL sslmode from URL, explicit setting, or environment."""
    parsed = urlparse(database_url)
    query_params = parse_qs(parsed.query)
    if "sslmode" in query_params:
        return None  # Respect sslmode already specified in DATABASE_URL

    if settings.database_ssl_mode:
        return settings.database_ssl_mode.strip()

    hostname = (parsed.hostname or "").lower()
    if hostname.endswith(".supabase.co") or hostname.endswith(".supabase.com"):
        return "require"
    if settings.aerovana_env.lower() == "production" and hostname not in _LOCAL_HOSTS:
        return "require"
    return None


def build_connect_kwargs(
    database_url: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Build psycopg connection keyword arguments with SSL and pooler compatibility."""
    cfg = settings or get_settings()
    resolved_url = (database_url or cfg.resolved_database_url()).strip()
    kwargs: dict[str, Any] = {
        "conninfo": resolved_url,
        "row_factory": dict_row,
        "prepare_threshold": cfg.database_prepare_threshold,
    }
    ssl_mode = _resolve_ssl_mode(resolved_url, cfg)
    if ssl_mode:
        kwargs["sslmode"] = ssl_mode
    return kwargs


def _get_or_create_pool(
    database_url: str | None = None,
    settings: Settings | None = None,
) -> ConnectionPool:
    cfg = settings or get_settings()
    kwargs = build_connect_kwargs(database_url=database_url, settings=cfg)
    cache_key = (
        kwargs["conninfo"],
        kwargs.get("sslmode"),
        kwargs.get("prepare_threshold"),
    )

    with _pool_lock:
        pool = _pools.get(cache_key)
        if pool is not None and not pool.closed:
            return pool

        connect_kwargs: dict[str, Any] = {
            "row_factory": dict_row,
            "prepare_threshold": kwargs["prepare_threshold"],
        }
        if "sslmode" in kwargs:
            connect_kwargs["sslmode"] = kwargs["sslmode"]

        pool = ConnectionPool(
            conninfo=kwargs["conninfo"],
            min_size=cfg.database_pool_min_size,
            max_size=cfg.database_pool_max_size,
            timeout=cfg.database_pool_timeout,
            kwargs=connect_kwargs,
            open=True,
        )
        _pools[cache_key] = pool
        return pool


def init_pool(database_url: str | None = None) -> ConnectionPool | None:
    """Initialize the PostgreSQL connection pool in production mode if pooling is enabled."""
    cfg = get_settings()
    if database_url is None and not cfg.is_production:
        return None
    if cfg.is_production:
        cfg.validate_production_settings()
    if not cfg.database_use_pool:
        return None
    return _get_or_create_pool(database_url=database_url, settings=cfg)


def close_pools() -> None:
    """Close all active PostgreSQL connection pools cleanly."""
    with _pool_lock:
        for pool in _pools.values():
            if not pool.closed:
                pool.close()
        _pools.clear()


@contextmanager
def _get_sqlite_connection(sqlite_path: Path) -> Iterator[DatabaseConnection]:
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(sqlite_path), timeout=30.0)
    conn.row_factory = _sqlite_dict_row_factory
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        yield DatabaseConnection(conn, "sqlite")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def _get_postgres_connection(
    database_url: str | None,
    cfg: Settings,
) -> Iterator[DatabaseConnection]:
    if cfg.database_use_pool:
        pool = _get_or_create_pool(database_url=database_url, settings=cfg)
        try:
            with pool.connection() as conn:
                try:
                    yield DatabaseConnection(conn, "postgres")
                    conn.commit()
                except Exception:
                    if not conn.closed:
                        conn.rollback()
                    raise
        except psycopg.Error as exc:
            logger.error("PostgreSQL operation failed: %s", exc)
            raise
    else:
        kwargs = build_connect_kwargs(database_url=database_url, settings=cfg)
        conn: psycopg.Connection[dict[str, Any]] | None = None
        try:
            conn = psycopg.connect(**kwargs)
            yield DatabaseConnection(conn, "postgres")
            conn.commit()
        except psycopg.Error as exc:
            if conn is not None and not conn.closed:
                conn.rollback()
            logger.error("PostgreSQL operation failed: %s", exc)
            raise
        except Exception:
            if conn is not None and not conn.closed:
                conn.rollback()
            raise
        finally:
            if conn is not None and not conn.closed:
                conn.close()


@contextmanager
def get_connection(
    database_url: str | None = None,
    *,
    sqlite_path: Path | None = None,
) -> Iterator[DatabaseConnection]:
    """Yield a dialect-aware connection (SQLite in development, PostgreSQL in production)."""
    cfg = get_settings()
    if database_url is not None or cfg.is_production:
        if cfg.is_production and database_url is None:
            cfg.validate_production_settings()
        with _get_postgres_connection(database_url=database_url, cfg=cfg) as conn:
            yield conn
        return

    resolved_sqlite_path = sqlite_path or cfg.sqlite_path
    with _get_sqlite_connection(resolved_sqlite_path) as conn:
        yield conn


def check_connection(
    database_url: str | None = None,
    *,
    sqlite_path: Path | None = None,
) -> bool:
    """Verify database connectivity using a lightweight query."""
    try:
        with get_connection(database_url=database_url, sqlite_path=sqlite_path) as conn:
            row = conn.fetchone("SELECT 1 AS ok")
            return bool(row and row["ok"] == 1)
    except Exception as exc:
        logger.warning("Database connectivity check failed: %s", exc)
        return False


def verify_schema(
    database_url: str | None = None,
    *,
    sqlite_path: Path | None = None,
) -> None:
    """Verify required tables exist (must be created via migrations, not runtime DDL)."""
    with get_connection(database_url=database_url, sqlite_path=sqlite_path) as conn:
        if conn.dialect == "sqlite":
            rows = conn.fetchall(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('tasks', 'evaluations')"
            )
            names = {str(r["name"]) for r in rows}
            if "tasks" not in names or "evaluations" not in names:
                raise RuntimeError(
                    "SQLite schema is not initialized (missing 'tasks' or 'evaluations'). "
                    "Run migrations first: python -m app.core.migrations"
                )
            return

        row = conn.fetchone(
            """
            SELECT
                to_regclass('tasks') IS NOT NULL AS has_tasks,
                to_regclass('evaluations') IS NOT NULL AS has_evaluations
            """
        )
        if not row or not row["has_tasks"] or not row["has_evaluations"]:
            raise RuntimeError(
                "PostgreSQL schema is not initialized (missing 'tasks' or 'evaluations'). "
                "Run migrations first: python -m app.core.migrations"
            )
