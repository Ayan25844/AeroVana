from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.api.routes import analytics, backgrounds, evaluations, health, tasks
from app.core.config import get_settings
from app.core.database import close_pools, init_pool, verify_schema
from app.core.migrations import apply_sqlite_migrations


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.generated_dir.mkdir(parents=True, exist_ok=True)
    if settings.is_production:
        settings.validate_production_settings()
        init_pool()
    else:
        apply_sqlite_migrations(settings.sqlite_path)
    verify_schema()
    _app.state.annotation_proposal_client = httpx.Client(
        timeout=settings.agnes_timeout_seconds
    )
    try:
        yield
    finally:
        annotation_proposal_client = getattr(
            _app.state, "annotation_proposal_client", None
        )
        if annotation_proposal_client is not None:
            annotation_proposal_client.close()
        close_pools()


def create_app() -> FastAPI:
    settings = get_settings()
    settings.generated_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(
        title="AeroVana Synthetic Visual Task & Evaluation Engine",
        version=settings.aerovana_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/generated/{filename}")
    async def serve_generated_image(filename: str) -> Response:
        safe_name = filename.strip()
        if "/" in safe_name or "\\" in safe_name or ".." in safe_name:
            raise HTTPException(status_code=400, detail="Invalid filename.")
        generated_root = settings.generated_dir.resolve()
        file_path = (generated_root / safe_name).resolve()
        if not file_path.is_relative_to(generated_root) or not file_path.is_file():
            raise HTTPException(status_code=404, detail="Generated image not found.")
        return Response(content=file_path.read_bytes(), media_type="image/png")

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(tasks.router, prefix=api_prefix)
    app.include_router(evaluations.router, prefix=api_prefix)
    app.include_router(analytics.router, prefix=api_prefix)
    app.include_router(backgrounds.router, prefix=api_prefix)

    return app


app = create_app()
