from __future__ import annotations

import argparse
import logging
import sqlite3
from pathlib import Path

import psycopg
from psycopg import sql

from app.core.config import get_settings
from app.core.database import build_connect_kwargs

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"
SQLITE_MIGRATIONS_DIR = MIGRATIONS_DIR / "sqlite"


def _ensure_pg_migrations_table(conn: psycopg.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )


def _ensure_sqlite_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )


def get_migration_files(migrations_dir: Path | None = None) -> list[Path]:
    directory = migrations_dir or MIGRATIONS_DIR
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.sql"))


def get_sqlite_migration_files(migrations_dir: Path | None = None) -> list[Path]:
    directory = migrations_dir or SQLITE_MIGRATIONS_DIR
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.sql"))


def get_applied_sqlite_migrations(sqlite_path: Path | None = None) -> list[str]:
    target_path = sqlite_path or get_settings().sqlite_path
    if not target_path.exists():
        return []
    conn = sqlite3.connect(str(target_path), timeout=30.0)
    try:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
        ).fetchone()
        if row is None:
            return []
        rows = conn.execute(
            "SELECT version FROM schema_migrations ORDER BY version ASC"
        ).fetchall()
        return [str(r[0]) for r in rows]
    finally:
        conn.close()


def apply_sqlite_migrations(
    sqlite_path: Path | None = None,
    *,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply all pending SQLite migrations in deterministic filename order."""
    files = get_sqlite_migration_files(migrations_dir)
    if not files:
        logger.info("No SQLite migration files found in %s", migrations_dir or SQLITE_MIGRATIONS_DIR)
        return []

    target_path = sqlite_path or get_settings().sqlite_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    applied_now: list[str] = []

    conn = sqlite3.connect(str(target_path), timeout=30.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        _ensure_sqlite_migrations_table(conn)
        existing_rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        already_applied = {str(r[0]) for r in existing_rows}
        conn.commit()

        for migration_file in files:
            version = migration_file.name
            if version in already_applied:
                continue

            ddl = migration_file.read_text(encoding="utf-8").strip()
            if not ddl:
                continue

            logger.info("Applying SQLite migration %s to %s", version, target_path)
            conn.executescript(ddl)
            conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)",
                (version,),
            )
            conn.commit()
            applied_now.append(version)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return applied_now


def get_applied_migrations(
    database_url: str | None = None,
    schema: str | None = None,
) -> list[str]:
    kwargs = build_connect_kwargs(database_url=database_url)
    with psycopg.connect(**kwargs) as conn:
        if schema:
            conn.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
        reg = conn.execute("SELECT to_regclass('schema_migrations') AS table_name").fetchone()
        if not reg or reg["table_name"] is None:
            return []
        rows = conn.execute(
            "SELECT version FROM schema_migrations ORDER BY version ASC"
        ).fetchall()
        return [str(r["version"]) for r in rows]


def apply_migrations(
    database_url: str | None = None,
    *,
    schema: str | None = None,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply all pending PostgreSQL SQL migrations in deterministic filename order."""
    files = get_migration_files(migrations_dir)
    if not files:
        logger.info("No migration files found in %s", migrations_dir or MIGRATIONS_DIR)
        return []

    kwargs = build_connect_kwargs(database_url=database_url)
    applied_now: list[str] = []

    with psycopg.connect(**kwargs) as conn:
        try:
            if schema:
                conn.execute(
                    sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))
                )
                conn.execute(
                    sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema))
                )

            _ensure_pg_migrations_table(conn)
            existing_rows = conn.execute(
                "SELECT version FROM schema_migrations"
            ).fetchall()
            already_applied = {str(r["version"]) for r in existing_rows}
            conn.commit()

            for migration_file in files:
                version = migration_file.name
                if version in already_applied:
                    continue

                ddl = migration_file.read_text(encoding="utf-8").strip()
                if not ddl:
                    continue

                logger.info("Applying PostgreSQL migration %s", version)
                with conn.transaction():
                    conn.execute(ddl)
                    conn.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s)",
                        (version,),
                    )
                applied_now.append(version)
        except Exception:
            if not conn.closed:
                conn.rollback()
            raise

    return applied_now


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="AeroVana database migration runner")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional PostgreSQL connection URL (forces PostgreSQL mode).",
    )
    parser.add_argument(
        "--sqlite-path",
        default=None,
        help="Optional SQLite database file path (forces SQLite mode).",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show applied and pending migrations without applying changes.",
    )
    args = parser.parse_args()

    settings = get_settings()
    use_postgres = bool(args.database_url) or (not args.sqlite_path and settings.is_production)

    if use_postgres:
        files = get_migration_files()
        applied = set(get_applied_migrations(database_url=args.database_url))

        if args.status:
            print("Applied migrations (PostgreSQL):")
            for version in sorted(applied):
                print(f"  [x] {version}")
            pending = [f.name for f in files if f.name not in applied]
            print("Pending migrations (PostgreSQL):")
            for version in pending:
                print(f"  [ ] {version}")
            return

        newly_applied = apply_migrations(database_url=args.database_url)
        if newly_applied:
            print("Applied PostgreSQL migrations:", ", ".join(newly_applied))
        else:
            print("PostgreSQL schema is already up to date.")
        return

    sqlite_target = Path(args.sqlite_path) if args.sqlite_path else settings.sqlite_path
    files = get_sqlite_migration_files()
    applied = set(get_applied_sqlite_migrations(sqlite_path=sqlite_target))

    if args.status:
        print(f"Applied migrations (SQLite: {sqlite_target}):")
        for version in sorted(applied):
            print(f"  [x] {version}")
        pending = [f.name for f in files if f.name not in applied]
        print(f"Pending migrations (SQLite: {sqlite_target}):")
        for version in pending:
            print(f"  [ ] {version}")
        return

    newly_applied = apply_sqlite_migrations(sqlite_path=sqlite_target)
    if newly_applied:
        print("Applied SQLite migrations:", ", ".join(newly_applied))
    else:
        print("SQLite schema is already up to date.")


if __name__ == "__main__":
    main()
