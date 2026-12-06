from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
import pytest
from pydantic import ValidationError

from app.datasets.background_metadata import (
    BackgroundMetadata,
    BackgroundMetadataCatalog,
    PlacementZone,
    apply_human_review_patch,
)
from app.datasets.classifier import generate_background_catalog, validate_and_analyze_mask
from app.datasets.schemas import DatasetManifest, DatasetManifestEntry
from app.schemas.task import NormalizedBoundingBox


def _create_image(path: Path, size: tuple[int, int] = (640, 480)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(50, 90, 120)).save(path, format="JPEG")


def _create_mask(path: Path, size: tuple[int, int] = (640, 480)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mask = Image.new("L", size, color=0)
    # Paint top half sky (170), bottom-left flood (255), bottom-right building (85)
    w, h = size
    for y in range(h):
        for x in range(w):
            if y < h // 4:
                mask.putpixel((x, y), 170)
            elif x < w // 2:
                mask.putpixel((x, y), 255)
            else:
                mask.putpixel((x, y), 85)
    mask.save(path, format="PNG")


def test_metadata_validation_and_invalid_values() -> None:
    # Invalid environment_type
    with pytest.raises(ValidationError):
        BackgroundMetadata(
            background_id="bg_1",
            source_dataset="aifloodsense",
            original_filename="001.jpg",
            local_path="001.jpg",
            width=1024,
            height=768,
            sha256="abc",
            licence_name="CC BY 4.0",
            environment_type="space_station",  # type: ignore[arg-type]
        )

    # compositing_approved=True requires human_review_status == "approved"
    with pytest.raises(ValidationError):
        BackgroundMetadata(
            background_id="bg_1",
            source_dataset="aifloodsense",
            original_filename="001.jpg",
            local_path="001.jpg",
            width=1024,
            height=768,
            sha256="abc",
            licence_name="CC BY 4.0",
            human_review_status="unreviewed",
            compositing_approved=True,
        )


def test_normalized_placement_zone_bounds() -> None:
    zone = PlacementZone(
        region=NormalizedBoundingBox(x=0.1, y=0.2, width=0.5, height=0.5),
        review_status="unreviewed",
    )
    assert zone.region.x == 0.1

    # Exceeding 1.0 in x + width must fail
    with pytest.raises(ValidationError):
        PlacementZone(
            region=NormalizedBoundingBox(x=0.7, y=0.1, width=0.5, height=0.2),
        )

    # Negative / >1.0 coordinates fail NormalizedBoundingBox validation
    with pytest.raises(ValidationError):
        NormalizedBoundingBox(x=-0.1, y=0.0, width=0.5, height=0.5)


def test_mask_validation_missing_and_mismatched(tmp_path: Path) -> None:
    missing_metrics, missing_regions = validate_and_analyze_mask(None, 640, 480)
    assert missing_metrics.validation_status == "missing"
    assert missing_regions == []

    # Mismatched dimensions
    bad_size_mask = tmp_path / "bad_size.png"
    _create_mask(bad_size_mask, size=(320, 240))
    bad_metrics, bad_regions = validate_and_analyze_mask(bad_size_mask, 640, 480)
    assert bad_metrics.validation_status == "invalid"
    assert "do not match" in (bad_metrics.validation_error or "")
    assert bad_regions == []

    # Unexpected pixel values
    bad_val_mask = tmp_path / "bad_val.png"
    Image.new("L", (640, 480), color=123).save(bad_val_mask, format="PNG")
    val_metrics, _ = validate_and_analyze_mask(bad_val_mask, 640, 480)
    assert val_metrics.validation_status == "invalid"
    assert "Unexpected mask pixel values" in (val_metrics.validation_error or "")


def test_catalog_generation_missing_image_and_resume_preserves_human_edits(
    tmp_path: Path,
) -> None:
    curated = tmp_path / "curated"
    img1 = curated / "images" / "aifloodsense" / "001.jpg"
    mask1 = curated / "annotations" / "aifloodsense" / "masks" / "001.png"
    _create_image(img1, (640, 480))
    _create_mask(mask1, (640, 480))

    # Second image intentionally missing on disk
    img2_missing = curated / "images" / "aifloodsense" / "002.jpg"

    manifest = DatasetManifest(
        generated_at="2026-12-06T00:00:00+00:00",
        sources_requested=["aifloodsense"],
        limit=100,
        min_width=640,
        min_height=480,
        total_scanned=2,
        curated_count=2,
        rejected_count=0,
        near_duplicate_flagged_count=0,
        entries=[
            DatasetManifestEntry(
                id="aifloodsense_0001",
                source_dataset="aifloodsense",
                original_filename="001.jpg",
                original_relative_path="train/images/001.jpg",
                local_path=str(img1),
                width=640,
                height=480,
                format="JPEG",
                sha256="sha1",
                perceptual_hash="0000000000000000",
                licence_name="CC BY 4.0",
                annotation_paths=[str(mask1)],
            ),
            DatasetManifestEntry(
                id="aifloodsense_0002",
                source_dataset="aifloodsense",
                original_filename="002.jpg",
                original_relative_path="train/images/002.jpg",
                local_path=str(img2_missing),
                width=640,
                height=480,
                format="JPEG",
                sha256="sha2",
                perceptual_hash="0000000000000001",
                licence_name="CC BY 4.0",
                annotation_paths=[],
            ),
        ],
    )
    manifest_path = curated / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    out_path = curated / "background_metadata.json"
    catalog = generate_background_catalog(manifest_path=manifest_path, output_path=out_path, resume=True)

    assert catalog.total_backgrounds == 2
    assert catalog.missing_images_count == 1
    assert catalog.invalid_masks_count == 1

    e1 = catalog.entries[0]
    assert e1.environment_type == "unknown"
    assert e1.camera_view == "unknown"
    assert e1.flood_severity == "uncertain"
    assert e1.existing_objects.people.count is None
    assert e1.existing_objects.people.status == "unknown"
    assert e1.mask_metrics.validation_status == "valid"
    assert e1.mask_metrics.flood_pixel_ratio is not None and e1.mask_metrics.flood_pixel_ratio > 0.0
    assert len(e1.candidate_water_regions) == 1
    assert e1.boat_placement_zones == []
    assert e1.compositing_approved is False

    # Apply human review correction
    catalog.entries[0] = apply_human_review_patch(
        e1,
        {
            "environment_type": "residential",
            "camera_view": "oblique",
            "flood_severity": "medium",
            "human_review_status": "approved",
            "compositing_approved": True,
            "review_notes": "Verified residential flood scene.",
        },
    )
    catalog.save(out_path)

    # Re-run with resume=True: human corrections must be preserved
    resumed = generate_background_catalog(manifest_path=manifest_path, output_path=out_path, resume=True)
    r1 = resumed.entries[0]
    assert r1.environment_type == "residential"
    assert r1.camera_view == "oblique"
    assert r1.flood_severity == "medium"
    assert r1.human_review_status == "approved"
    assert r1.compositing_approved is True
    assert r1.classification_source == "human_confirmed"
    assert r1.review_notes == "Verified residential flood scene."
    assert [e.background_id for e in resumed.entries] == ["aifloodsense_0001", "aifloodsense_0002"]


def test_resume_preserves_review_decision_even_without_confirmed_fields(
    tmp_path: Path,
) -> None:
    curated = tmp_path / "curated"
    img1 = curated / "images" / "aifloodsense" / "001.jpg"
    mask1 = curated / "annotations" / "aifloodsense" / "masks" / "001.png"
    _create_image(img1, (640, 480))
    _create_mask(mask1, (640, 480))

    manifest = DatasetManifest(
        generated_at="2026-12-06T00:00:00+00:00",
        sources_requested=["aifloodsense"],
        limit=100,
        min_width=640,
        min_height=480,
        total_scanned=1,
        curated_count=1,
        rejected_count=0,
        near_duplicate_flagged_count=0,
        entries=[
            DatasetManifestEntry(
                id="aifloodsense_0001",
                source_dataset="aifloodsense",
                original_filename="001.jpg",
                original_relative_path="train/images/001.jpg",
                local_path=str(img1),
                width=640,
                height=480,
                format="JPEG",
                sha256="sha1",
                perceptual_hash="0000000000000000",
                licence_name="CC BY 4.0",
                annotation_paths=[str(mask1)],
            )
        ],
    )
    manifest_path = curated / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    out_path = curated / "background_metadata.json"
    catalog = generate_background_catalog(manifest_path=manifest_path, output_path=out_path, resume=True)

    # Simulate an entry where review decision + compositing approval were set,
    # but classification_source is still "auto_suggested" and human_confirmed_fields is [].
    entry = catalog.entries[0]
    entry.classification_source = "auto_suggested"
    entry.human_confirmed_fields = []
    entry.human_review_status = "approved"
    entry.compositing_approved = True
    entry.review_notes = "Approved directly after visual check."
    entry.classification_confidence = 0.0  # Unconfirmed field; should update from fresh suggestion
    catalog.save(out_path)

    resumed = generate_background_catalog(manifest_path=manifest_path, output_path=out_path, resume=True)
    r1 = resumed.entries[0]
    assert r1.human_review_status == "approved"
    assert r1.compositing_approved is True
    assert r1.human_confirmed_fields == []
    assert r1.review_notes == "Approved directly after visual check."
    # Fresh automated suggestion still updates unconfirmed fields
    assert r1.classification_confidence == 0.4


def test_preliminary_observation_patch_does_not_mark_human_confirmed() -> None:
    entry = BackgroundMetadata(
        background_id="aifloodsense_0051",
        source_dataset="aifloodsense",
        original_filename="261.jpg",
        local_path="261.jpg",
        width=1024,
        height=768,
        sha256="sha51",
        licence_name="CC BY 4.0",
        environment_type="unknown",
        camera_view="unknown",
        flood_severity="uncertain",
        classification_source="auto_suggested",
        human_review_status="unreviewed",
        compositing_approved=False,
    )

    updated = apply_human_review_patch(
        entry,
        {
            "background_id": "aifloodsense_0051",
            "human_review_status": "unreviewed",
            "compositing_approved": False,
            "review_notes": "Preliminary Copilot visual observation; human verification pending.",
        },
    )

    assert updated.review_notes == "Preliminary Copilot visual observation; human verification pending."
    assert updated.classification_source == "auto_suggested"
    assert updated.human_confirmed_fields == []
    assert updated.human_review_status == "unreviewed"
    assert updated.compositing_approved is False
    assert updated.environment_type == "unknown"
    assert updated.camera_view == "unknown"
    assert updated.flood_severity == "uncertain"
