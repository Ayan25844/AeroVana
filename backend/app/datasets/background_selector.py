from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import random
from typing import Any, Optional

import httpx

from app.core.config import get_settings
from app.datasets.background_metadata import (
    BackgroundMetadata,
    BackgroundMetadataCatalog,
)
from app.schemas.scene import SceneConfig


ENVIRONMENT_HINT_MAP: dict[str, set[str]] = {
    "urban_settlement": {"urban"},
    "rural_village": {"agricultural_candidate", "agricultural", "open_area", "mixed"},
    "agricultural_region": {"agricultural_candidate", "agricultural", "open_area"},
    "flooded_highway": {"urban", "open_area", "mixed", "agricultural_candidate"},
}

CAMERA_HINT_MAP: dict[str, set[str]] = {
    "aerial_drone": {"top_down", "oblique"},
    "high_angle_drone": {"top_down", "oblique"},
    "oblique_aerial": {"oblique", "front_oblique"},
}


@dataclass(frozen=True)
class SelectedBackground:
    """Read-only background selection metadata attached to a PlannedScene."""

    background_id: str
    source_dataset: str
    image_path: str
    width: int
    height: int
    flood_pixel_ratio: Optional[float]
    environment_type: str
    environment_suggestion: Optional[str]
    camera_view: str
    camera_view_suggestion: Optional[str]
    flood_severity: str
    human_review_status: str
    compositing_approved: bool
    existing_objects: dict[str, Any]
    licence_name: str
    licence_url: Optional[str]
    mask_path: Optional[str] = None


def _resolve_image_path(raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return get_settings().resolve_path(raw_path)


def _storage_object_path(raw_path: str) -> str:
    normalized = raw_path.replace("\\", "/")
    marker = "data/datasets/curated/"
    idx = normalized.lower().find(marker)
    if idx != -1:
        return "curated/" + normalized[idx + len(marker) :]
    return f"curated/{normalized.lstrip('/')}"


def _ensure_local_asset(raw_path: str) -> Path:
    resolved = _resolve_image_path(raw_path)
    if resolved.is_file():
        return resolved
    settings = get_settings()
    if settings.storage_backend != "supabase":
        return resolved

    supabase_url = settings.resolved_supabase_url()
    service_role_key = settings.resolved_supabase_service_role_key()
    bucket = settings.supabase_storage_bucket.strip()
    object_path = _storage_object_path(raw_path)
    url = f"{supabase_url}/storage/v1/object/{bucket}/{object_path}"
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
    }
    response = httpx.get(url, headers=headers, timeout=60.0)
    if response.status_code != 200:
        raise RuntimeError(
            f"Failed to download curated background '{object_path}' from Supabase Storage "
            f"({response.status_code}): {response.text}"
        )
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_bytes(response.content)
    return resolved


def _is_eligible(entry: BackgroundMetadata) -> bool:
    if not entry.image_exists:
        return False
    if entry.mask_metrics.validation_status != "valid":
        return False
    if get_settings().storage_backend == "supabase":
        return True
    return _resolve_image_path(entry.local_path).is_file()


def _matches_environment_hint(entry: BackgroundMetadata, env: str) -> bool:
    accepted = ENVIRONMENT_HINT_MAP.get(env)
    if not accepted:
        return True
    if entry.environment_type in accepted:
        return True
    if entry.environment_suggestion in accepted:
        return True
    return False


def _matches_camera_hint(entry: BackgroundMetadata, perspective: str) -> bool:
    accepted = CAMERA_HINT_MAP.get(perspective)
    if not accepted:
        return True
    if entry.camera_view in accepted:
        return True
    if entry.camera_view_suggestion in accepted:
        return True
    return False


def _to_selected_background(entry: BackgroundMetadata) -> SelectedBackground:
    resolved_path = str(_ensure_local_asset(entry.local_path))
    return SelectedBackground(
        background_id=entry.background_id,
        source_dataset=entry.source_dataset,
        image_path=resolved_path,
        width=entry.width,
        height=entry.height,
        flood_pixel_ratio=entry.mask_metrics.flood_pixel_ratio,
        environment_type=entry.environment_type,
        environment_suggestion=entry.environment_suggestion,
        camera_view=entry.camera_view,
        camera_view_suggestion=entry.camera_view_suggestion,
        flood_severity=entry.flood_severity,
        human_review_status=entry.human_review_status,
        compositing_approved=entry.compositing_approved,
        existing_objects=entry.existing_objects.model_dump(),
        licence_name=entry.licence_name,
        licence_url=entry.licence_url,
        mask_path=(
            str(_resolve_image_path(entry.mask_metrics.mask_path))
            if entry.mask_metrics.mask_path
            else None
        ),
    )


class BackgroundSelector:
    """Selects eligible real flood backgrounds from the curated metadata catalog."""

    def __init__(
        self,
        catalog_path: Optional[Path] = None,
        catalog: Optional[BackgroundMetadataCatalog] = None,
    ):
        settings = get_settings()
        self.catalog_path = catalog_path or (
            settings.datasets_dir / "curated" / "background_metadata.json"
        )
        self._catalog = catalog

    def load_catalog(self) -> BackgroundMetadataCatalog:
        if self._catalog is not None:
            return self._catalog
        if not self.catalog_path.is_file():
            raise FileNotFoundError(
                f"Background metadata catalog not found: {self.catalog_path}"
            )
        return BackgroundMetadataCatalog.load(self.catalog_path)

    def select(self, config: SceneConfig, rng: random.Random) -> SelectedBackground:
        catalog = self.load_catalog()

        # 1. Explicit background_id selection
        if config.background_id is not None:
            for entry in catalog.entries:
                if entry.background_id == config.background_id:
                    if not _is_eligible(entry):
                        raise ValueError(
                            f"Requested background '{config.background_id}' is not eligible "
                            f"(image_exists={entry.image_exists}, "
                            f"mask={entry.mask_metrics.validation_status})."
                        )
                    return _to_selected_background(entry)
            raise ValueError(
                f"Requested background_id '{config.background_id}' not found in catalog."
            )

        # 2. Eligible candidates (existing image + valid mask)
        candidates = [entry for entry in catalog.entries if _is_eligible(entry)]
        if not candidates:
            raise ValueError("No eligible backgrounds found in metadata catalog.")

        # 3. Explicit flood_pixel_ratio range constraints (only when provided)
        if config.background_min_flood_ratio is not None:
            candidates = [
                c
                for c in candidates
                if c.mask_metrics.flood_pixel_ratio is not None
                and c.mask_metrics.flood_pixel_ratio >= config.background_min_flood_ratio
            ]
        if config.background_max_flood_ratio is not None:
            candidates = [
                c
                for c in candidates
                if c.mask_metrics.flood_pixel_ratio is not None
                and c.mask_metrics.flood_pixel_ratio <= config.background_max_flood_ratio
            ]

        if not candidates:
            raise ValueError(
                "No eligible backgrounds match the requested flood_pixel_ratio constraints."
            )

        # 4. Environment and camera-view hints (soft filter -> fallback to previous pool if empty)
        env_matched = [c for c in candidates if _matches_environment_hint(c, config.environment)]
        if env_matched:
            candidates = env_matched

        cam_matched = [c for c in candidates if _matches_camera_hint(c, config.camera_perspective)]
        if cam_matched:
            candidates = cam_matched

        chosen = rng.choice(candidates)
        return _to_selected_background(chosen)
