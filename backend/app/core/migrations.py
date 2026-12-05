from __future__ import annotations

import argparse
import logging
from pathlib import Path

import psycopg
from psycopg import sql

from app.core.database import build_connect_kwargs

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def _ensure_migrations_table(conn: psycopg.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )


def get_migration_files(migrations_dir: Path | None = None) -> list[Path]:
    directory = migrations_dir or MIGRATIONS_DIR
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.sql"))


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
    """Apply all pending SQL migrations in deterministic filename order."""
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

            _ensure_migrations_table(conn)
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
    parser = argparse.ArgumentParser(description="AeroVana PostgreSQL migration runner")
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional PostgreSQL connection URL (defaults to DATABASE_URL from env/.env).",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show applied and pending migrations without applying changes.",
    )
    args = parser.parse_args()

    files = get_migration_files()
    applied = set(get_applied_migrations(database_url=args.database_url))

    if args.status:
        print("Applied migrations:")
        for version in sorted(applied):
            print(f"  [x] {version}")
        pending = [f.name for f in files if f.name not in applied]
        print("Pending migrations:")
        for version in pending:
            print(f"  [ ] {version}")
        return

    newly_applied = apply_migrations(database_url=args.database_url)
    if newly_applied:
        print("Applied migrations:", ", ".join(newly_applied))
    else:
        print("Database schema is already up to date.")


if __name__ == "__main__":
    main()
