from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.datasets.background_selector import BackgroundSelector, _is_eligible, _resolve_image_path


router = APIRouter(prefix="/backgrounds", tags=["backgrounds"])


class BackgroundCatalogItem(BaseModel):
    background_id: str
    source_dataset: str
    original_filename: str
    width: int
    height: int
    flood_pixel_ratio: Optional[float] = None
    environment_type: str
    environment_suggestion: Optional[str] = None
    camera_view: str
    camera_view_suggestion: Optional[str] = None
    human_review_status: str
    compositing_approved: bool
    review_notes: Optional[str] = None


@router.get("", response_model=list[BackgroundCatalogItem])
async def list_backgrounds(limit: int = Query(default=100, ge=1, le=200)) -> list[BackgroundCatalogItem]:
    """List eligible curated flood backgrounds from background_metadata.json."""
    selector = BackgroundSelector()
    if not selector.catalog_path.is_file():
        return []
    catalog = selector.load_catalog()
    items: list[BackgroundCatalogItem] = []
    for entry in catalog.entries:
        if not _is_eligible(entry):
            continue
        items.append(
            BackgroundCatalogItem(
                background_id=entry.background_id,
                source_dataset=entry.source_dataset,
                original_filename=entry.original_filename,
                width=entry.width,
                height=entry.height,
                flood_pixel_ratio=entry.mask_metrics.flood_pixel_ratio,
                environment_type=entry.environment_type,
                environment_suggestion=entry.environment_suggestion,
                camera_view=entry.camera_view,
                camera_view_suggestion=entry.camera_view_suggestion,
                human_review_status=entry.human_review_status,
                compositing_approved=entry.compositing_approved,
                review_notes=entry.review_notes,
            )
        )
        if len(items) >= limit:
            break
    return items


@router.get("/{background_id}/image")
async def get_background_image(background_id: str) -> Response:
    """Serve the local curated background image for read-only UI preview."""
    selector = BackgroundSelector()
    if not selector.catalog_path.is_file():
        raise HTTPException(status_code=404, detail="Background catalog not found.")
    catalog = selector.load_catalog()
    for entry in catalog.entries:
        if entry.background_id == background_id:
            img_path = _resolve_image_path(entry.local_path)
            if not img_path.is_file():
                raise HTTPException(status_code=404, detail="Background image file missing.")
            ext = img_path.suffix.lower()
            media_type = "image/png" if ext == ".png" else "image/jpeg"
            return Response(content=img_path.read_bytes(), media_type=media_type)
    raise HTTPException(status_code=404, detail=f"Background '{background_id}' not found.")
