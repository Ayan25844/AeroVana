from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
import psycopg
import pytest
from psycopg import sql

from app.core.config import get_settings
from app.core.database import build_connect_kwargs, close_pools
from app.core.migrations import apply_migrations
from app.storage.image_storage import ImageStorage


def _with_search_path(database_url: str, schema: str) -> str:
    parts = urlsplit(database_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    existing_opts = query.get("options", "").strip()
    search_opt = f"-csearch_path={schema},public"
    query["options"] = f"{existing_opts} {search_opt}".strip() if existing_opts else search_opt
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate generated images, environment, and mocked Supabase Storage per test."""
    data_dir = tmp_path / "data"
    gen_dir = data_dir / "generated"

    monkeypatch.setenv("AEROVANA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("AEROVANA_GENERATED_DIR", str(gen_dir))
    monkeypatch.setenv("SUPABASE_URL", "https://testproject.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "aerovana-scenes")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    stored_objects: dict[str, bytes] = {}

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.startswith("/storage/v1/object/aerovana-scenes/"):
            obj_name = path.rsplit("/", 1)[-1]
            stored_objects[obj_name] = request.content
            return httpx.Response(200, json={"Key": f"aerovana-scenes/{obj_name}"})
        if request.method in ("GET", "HEAD") and path.startswith("/storage/v1/object/public/aerovana-scenes/"):
            obj_name = path.rsplit("/", 1)[-1]
            if obj_name not in stored_objects:
                return httpx.Response(404, json={"error": "Not found"})
            content = b"" if request.method == "HEAD" else stored_objects[obj_name]
            return httpx.Response(200, content=content, headers={"Content-Type": "image/png"})
        return httpx.Response(404, json={"error": "Unexpected route"})

    mock_client = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    monkeypatch.setattr(
        ImageStorage,
        "_get_client",
        lambda self: (self._http_client, False) if self._http_client is not None else (mock_client, False),
    )

    get_settings.cache_clear()
    yield
    mock_client.close()
    close_pools()
    get_settings.cache_clear()


@pytest.fixture()
def isolated_db(monkeypatch: pytest.MonkeyPatch):
    """Provision an isolated PostgreSQL schema per test and drop it on teardown."""
    get_settings.cache_clear()
    settings = get_settings()
    base_url = settings.resolved_database_url(use_test=True)
    schema_name = f"test_{uuid.uuid4().hex[:12]}"

    apply_migrations(base_url, schema=schema_name)

    scoped_url = _with_search_path(base_url, schema_name)
    monkeypatch.setenv("DATABASE_URL", scoped_url)
    monkeypatch.setenv("TEST_DATABASE_URL", scoped_url)
    get_settings.cache_clear()

    try:
        yield schema_name
    finally:
        close_pools()
        kwargs = build_connect_kwargs(database_url=base_url)
        with psycopg.connect(**kwargs) as conn:
            conn.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema_name))
            )
            conn.commit()
        get_settings.cache_clear()
