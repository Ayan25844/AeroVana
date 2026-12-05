-- Initial PostgreSQL schema for AeroVana
-- Preserves tasks and evaluations tables, constraints, indexes, and cascade behavior.

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    generation_stage TEXT,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL,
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
    payload_json JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_environment ON tasks(environment);
CREATE INDEX IF NOT EXISTS idx_tasks_capability ON tasks(capability);

CREATE TABLE IF NOT EXISTS evaluations (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    model_count INTEGER NOT NULL DEFAULT 0,
    accuracy DOUBLE PRECISION,
    payload_json JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evaluations_task_id ON evaluations(task_id);
CREATE INDEX IF NOT EXISTS idx_evaluations_created_at ON evaluations(created_at DESC);
