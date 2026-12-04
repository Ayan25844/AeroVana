from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    generation_stage TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    environment TEXT NOT NULL,
    flood_severity TEXT NOT NULL,
    weather TEXT NOT NULL,
    camera_perspective TEXT NOT NULL,
    capability TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    human_review_status TEXT NOT NULL DEFAULT 'unreviewed',
    question_count INTEGER NOT NULL DEFAULT 0,
    image_path TEXT,
    image_url TEXT,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_environment ON tasks(environment);
CREATE INDEX IF NOT EXISTS idx_tasks_capability ON tasks(capability);

CREATE TABLE IF NOT EXISTS evaluations (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    model_count INTEGER NOT NULL DEFAULT 0,
    accuracy REAL,
    payload_json TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_evaluations_task_id ON evaluations(task_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_created_at ON evaluations(created_at DESC);
"""


def init_db(db_path: Path | None = None) -> Path:
    """Ensure SQLite database directory and schema exist."""
    resolved = db_path or get_settings().db_path
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(resolved) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return resolved


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured with row factory and foreign keys."""
    resolved = db_path or get_settings().db_path
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
