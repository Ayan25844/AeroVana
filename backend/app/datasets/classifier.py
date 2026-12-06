from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings
from app.datasets.background_metadata import (
    BackgroundMetadata,
    BackgroundMetadataCatalog,
    CameraView,
    EnvironmentSuggestion,
    ExistingObjectsSummary,
    MaskMetrics,
    ObjectCountEstimate,
    PlacementZone,
    VisualCharacteristics,
    merge_preserving_human_corrections,
)
from app.datasets.schemas import DatasetManifest, DatasetManifestEntry
from app.schemas.task import NormalizedBoundingBox


EXPECTED_AIFLOODSENSE_MASK_VALUES = {0, 85, 170, 255}


def _load_csv_index(csv_path: Path, key_column: str) -> dict[str, dict[str, str]]:
    if not csv_path.is_file():
        return {}
    rows: dict[str, dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_key = (row.get(key_column) or "").strip()
            if raw_key:
                rows[raw_key] = {k: (v.strip() if isinstance(v, str) else "") for k, v in row.items()}
    return rows


def _parse_optional_nonneg_int(raw: Optional[str]) -> Optional[int]:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned or not cleaned.isdigit():
        return None
    return int(cleaned)


def _find_mask_path(entry: DatasetManifestEntry, annotations_dir: Path) -> Optional[Path]:
    stem = Path(entry.original_filename).stem
    for raw_ann in entry.annotation_paths:
        p = Path(raw_ann)
        if p.suffix.lower() == ".png" and p.stem == stem:
            return p
    # Fallback search inside curated annotations
    for candidate in annotations_dir.rglob(f"{stem}.png"):
        if "mask" in str(candidate).lower():
            return candidate
    return None


def validate_and_analyze_mask(
    mask_path: Optional[Path],
    expected_width: int,
    expected_height: int,
) -> tuple[MaskMetrics, list[PlacementZone]]:
    """Verify mask integrity, dimensions, and pixel values before computing ratios or regions."""
    if mask_path is None or not mask_path.is_file():
        return (
            MaskMetrics(
                validation_status="missing",
                validation_error="Corresponding segmentation mask file not found.",
                mask_path=str(mask_path) if mask_path else None,
            ),
            [],
        )

    try:
        with Image.open(mask_path) as img:
            img.verify()
        with Image.open(mask_path) as img:
            img.load()
            if img.size != (expected_width, expected_height):
                return (
                    MaskMetrics(
                        validation_status="invalid",
                        validation_error=(
                            f"Mask dimensions {img.size[0]}x{img.size[1]} do not match "
                            f"image dimensions {expected_width}x{expected_height}."
                        ),
                        mask_path=str(mask_path),
                    ),
                    [],
                )
            if img.mode not in ("L", "P", "1"):
                return (
                    MaskMetrics(
                        validation_status="invalid",
                        validation_error=(
                            f"Expected single-channel mask mode ('L'), got '{img.mode}'."
                        ),
                        mask_path=str(mask_path),
                    ),
                    [],
                )
            gray = img.convert("L")
            get_pixels = getattr(gray, "get_flattened_data", gray.getdata)
            pixels = list(get_pixels())
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        return (
            MaskMetrics(
                validation_status="invalid",
                validation_error=f"Corrupt or unreadable mask: {exc}",
                mask_path=str(mask_path),
            ),
            [],
        )

    unique_values = set(pixels)
    unexpected = unique_values - EXPECTED_AIFLOODSENSE_MASK_VALUES
    if unexpected:
        return (
            MaskMetrics(
                validation_status="invalid",
                validation_error=(
                    f"Unexpected mask pixel values {sorted(unexpected)}; "
                    f"expected subset of {sorted(EXPECTED_AIFLOODSENSE_MASK_VALUES)}."
                ),
                mask_path=str(mask_path),
            ),
            [],
        )

    total = len(pixels) or 1
    flood_count = pixels.count(255)
    sky_count = pixels.count(170)
    building_count = pixels.count(85)
    bg_count = pixels.count(0)

    metrics = MaskMetrics(
        validation_status="valid",
        mask_path=str(mask_path),
        flood_pixel_ratio=round(flood_count / total, 6),
        building_pixel_ratio=round(building_count / total, 6),
        sky_pixel_ratio=round(sky_count / total, 6),
        background_pixel_ratio=round(bg_count / total, 6),
    )

    candidate_regions: list[PlacementZone] = []
    if flood_count > 0:
        min_x, min_y = expected_width, expected_height
        max_x, max_y = 0, 0
        for idx, val in enumerate(pixels):
            if val == 255:
                y, x = divmod(idx, expected_width)
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

        if max_x >= min_x and max_y >= min_y:
            norm_x = round(min_x / expected_width, 4)
            norm_y = round(min_y / expected_height, 4)
            norm_w = round(min(1.0 - norm_x, (max_x - min_x + 1) / expected_width), 4)
            norm_h = round(min(1.0 - norm_y, (max_y - min_y + 1) / expected_height), 4)
            if norm_w > 0.0 and norm_h > 0.0:
                candidate_regions.append(
                    PlacementZone(
                        region=NormalizedBoundingBox(
                            x=norm_x, y=norm_y, width=norm_w, height=norm_h
                        ),
                        review_status="unreviewed",
                        source="auto_suggested",
                        notes=(
                            "Bounding region of flood-mask pixels (class 255). "
                            "Candidate water region only; not a confirmed boat placement zone."
                        ),
                    )
                )

    return metrics, candidate_regions


def _suggest_environment(raw_env: Optional[str]) -> Optional[EnvironmentSuggestion]:
    if not raw_env:
        return None
    val = raw_env.strip().lower()
    if val == "rural":
        return "agricultural_candidate"
    if "urban" in val:
        return "urban"
    return "unknown"


def _suggest_camera_view(raw_sky: Optional[str]) -> Optional[CameraView]:
    if not raw_sky:
        return None
    val = raw_sky.strip().lower()
    if val == "with sky":
        return "front_oblique"
    if val == "no sky":
        return "oblique"
    return "unknown"


def generate_background_catalog(
    manifest_path: Path | None = None,
    output_path: Path | None = None,
    *,
    resume: bool = True,
) -> BackgroundMetadataCatalog:
    """Generate or resume background classification metadata from manifest.json."""
    settings = get_settings()
    curated_dir = settings.datasets_dir / "curated"
    resolved_manifest_path = manifest_path or (curated_dir / "manifest.json")
    resolved_output_path = output_path or (curated_dir / "background_metadata.json")

    manifest = DatasetManifest.model_validate_json(
        resolved_manifest_path.read_text(encoding="utf-8")
    )

    existing_by_id: dict[str, BackgroundMetadata] = {}
    if resume and resolved_output_path.is_file():
        existing_catalog = BackgroundMetadataCatalog.load(resolved_output_path)
        existing_by_id = {entry.background_id: entry for entry in existing_catalog.entries}

    # Load AIFloodSense CSV annotations
    ann_root = curated_dir / "annotations" / "aifloodsense" / "AIFloodSense"
    meta_rows: dict[str, dict[str, str]] = {}
    meta_rows.update(_load_csv_index(ann_root / "AIFloodSense-train.csv", "IMAGE_ID"))
    meta_rows.update(_load_csv_index(ann_root / "AIFloodSense-test.csv", "IMAGE_ID"))

    vqa_rows: dict[str, dict[str, str]] = {}
    vqa_rows.update(_load_csv_index(ann_root / "AIFloodSense-VQA-train.csv", "Img Name"))
    vqa_rows.update(_load_csv_index(ann_root / "AIFloodSense-VQA-test.csv", "Img Name"))

    entries: list[BackgroundMetadata] = []
    for m_entry in manifest.entries:
        image_path = Path(m_entry.local_path)
        image_exists = image_path.is_file()

        stem = Path(m_entry.original_filename).stem
        csv_meta = meta_rows.get(stem, {})
        vqa_meta = vqa_rows.get(m_entry.original_filename, {})

        mask_path = _find_mask_path(m_entry, curated_dir / "annotations")
        mask_metrics, candidate_water_regions = validate_and_analyze_mask(
            mask_path, m_entry.width, m_entry.height
        )

        # Building count from VQA annotation if valid integer; otherwise unknown
        bldg_q = "How many buildings are in the image?"
        bldg_raw = vqa_meta.get(bldg_q)
        bldg_count = _parse_optional_nonneg_int(bldg_raw)
        bldg_estimate = ObjectCountEstimate(
            count=bldg_count,
            status="annotation_derived" if bldg_count is not None else "unknown",
            source_question=bldg_q if bldg_q in vqa_meta else None,
            raw_answer=bldg_raw if bldg_q in vqa_meta else None,
        )

        visual = VisualCharacteristics()
        if mask_metrics.validation_status == "valid":
            flood_ratio = mask_metrics.flood_pixel_ratio or 0.0
            bldg_ratio = mask_metrics.building_pixel_ratio or 0.0
            visual.water_available = flood_ratio > 0.0
            visual.open_water_available = flood_ratio > 0.0
            visual.buildings_available = bldg_ratio > 0.0
            visual.rooftops_available = bldg_ratio > 0.0

        fresh = BackgroundMetadata(
            background_id=m_entry.id,
            source_dataset=m_entry.source_dataset,
            original_filename=m_entry.original_filename,
            local_path=m_entry.local_path,
            image_exists=image_exists,
            width=m_entry.width,
            height=m_entry.height,
            sha256=m_entry.sha256,
            licence_name=m_entry.licence_name,
            licence_url=m_entry.licence_url,
            annotation_paths=list(m_entry.annotation_paths),
            original_annotations={
                "source_relative_path": m_entry.original_relative_path,
                "csv_metadata": csv_meta,
                "vqa_annotations": vqa_meta,
            },
            mask_metrics=mask_metrics,
            environment_type="unknown",
            environment_suggestion=_suggest_environment(csv_meta.get("ENVIRONMENT")),
            camera_view="unknown",
            camera_view_suggestion=_suggest_camera_view(csv_meta.get("SKY")),
            flood_severity="uncertain",
            visual_characteristics=visual,
            existing_objects=ExistingObjectsSummary(buildings=bldg_estimate),
            candidate_water_regions=candidate_water_regions,
            human_review_status="unreviewed",
            compositing_approved=False,
            classification_source="auto_suggested",
            classification_confidence=0.4 if mask_metrics.validation_status == "valid" else 0.1,
        )

        if m_entry.id in existing_by_id:
            fresh = merge_preserving_human_corrections(existing_by_id[m_entry.id], fresh)

        entries.append(fresh)

    catalog = BackgroundMetadataCatalog(
        generated_at=datetime.now(timezone.utc).isoformat(),
        manifest_path=str(resolved_manifest_path),
        total_backgrounds=len(entries),
        entries=entries,
    )
    catalog.save(resolved_output_path)
    return catalog
