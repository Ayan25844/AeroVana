from __future__ import annotations

from pathlib import Path

from PIL import Image
import pytest

from app.datasets.background_metadata import (
    BackgroundMetadata,
    BackgroundMetadataCatalog,
    MaskMetrics,
)
from app.datasets.background_selector import BackgroundSelector
from app.schemas.scene import SceneConfig
from app.services.scene_planner import ScenePlanner


def _make_img(path: Path, size: tuple[int, int] = (1024, 768)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color=(40, 80, 100)).save(path, format="JPEG")
    return path


def _build_test_catalog(tmp_path: Path) -> tuple[Path, BackgroundMetadataCatalog]:
    img_urban = _make_img(tmp_path / "urban.jpg")
    img_agri = _make_img(tmp_path / "agri.jpg")
    img_invalid_mask = _make_img(tmp_path / "invalid_mask.jpg")
    missing_img_path = tmp_path / "does_not_exist.jpg"

    entries = [
        BackgroundMetadata(
            background_id="bg_urban_01",
            source_dataset="aifloodsense",
            original_filename="urban.jpg",
            local_path=str(img_urban),
            image_exists=True,
            width=1024,
            height=768,
            sha256="sha_u",
            licence_name="CC BY 4.0",
            mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.52),
            environment_type="unknown",
            environment_suggestion="urban",
            camera_view="unknown",
            camera_view_suggestion="front_oblique",
            flood_severity="uncertain",
        ),
        BackgroundMetadata(
            background_id="bg_agri_01",
            source_dataset="aifloodsense",
            original_filename="agri.jpg",
            local_path=str(img_agri),
            image_exists=True,
            width=1024,
            height=768,
            sha256="sha_a",
            licence_name="CC BY 4.0",
            mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.25),
            environment_type="unknown",
            environment_suggestion="agricultural_candidate",
            camera_view="unknown",
            camera_view_suggestion="oblique",
            flood_severity="uncertain",
        ),
        BackgroundMetadata(
            background_id="bg_missing_file",
            source_dataset="aifloodsense",
            original_filename="does_not_exist.jpg",
            local_path=str(missing_img_path),
            image_exists=True,  # Even if stale flag is True, disk check must exclude it
            width=1024,
            height=768,
            sha256="sha_m",
            licence_name="CC BY 4.0",
            mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.40),
        ),
        BackgroundMetadata(
            background_id="bg_invalid_mask",
            source_dataset="aifloodsense",
            original_filename="invalid_mask.jpg",
            local_path=str(img_invalid_mask),
            image_exists=True,
            width=1024,
            height=768,
            sha256="sha_i",
            licence_name="CC BY 4.0",
            mask_metrics=MaskMetrics(validation_status="invalid", validation_error="bad mask"),
        ),
    ]
    catalog = BackgroundMetadataCatalog(
        generated_at="2026-12-06T00:00:00+00:00",
        manifest_path=str(tmp_path / "manifest.json"),
        total_backgrounds=len(entries),
        entries=entries,
    )
    catalog_path = tmp_path / "background_metadata.json"
    catalog.save(catalog_path)
    return catalog_path, catalog


def test_catalog_loading_and_valid_selection(tmp_path: Path) -> None:
    catalog_path, _ = _build_test_catalog(tmp_path)
    selector = BackgroundSelector(catalog_path=catalog_path)
    planner = ScenePlanner(background_selector=selector)

    config = SceneConfig(
        environment="urban_settlement",
        camera_perspective="oblique_aerial",
        seed=42,
        use_real_background=True,
    )
    scene = planner.plan(config)

    assert scene.selected_background is not None
    assert scene.selected_background.background_id == "bg_urban_01"
    assert Path(scene.selected_background.image_path).is_file()
    assert scene.width == 1024
    assert scene.height == 768
    assert scene.is_background_selection_only is True
    assert scene.objects == []
    assert scene.water_polygons == []
    # Suggestions are hints only; confirmed fields stay unknown
    assert scene.selected_background.environment_type == "unknown"
    assert scene.selected_background.environment_suggestion == "urban"
    assert scene.selected_background.camera_view == "unknown"
    assert scene.selected_background.camera_view_suggestion == "front_oblique"
    # Existing object counts remain unknown (None), never invented as 0
    assert scene.selected_background.existing_objects["people"]["count"] is None
    assert scene.selected_background.existing_objects["people"]["status"] == "unknown"
    assert scene.selected_background.compositing_approved is False


def test_excludes_missing_and_invalid_mask_images(tmp_path: Path) -> None:
    catalog_path, _ = _build_test_catalog(tmp_path)
    selector = BackgroundSelector(catalog_path=catalog_path)
    planner = ScenePlanner(background_selector=selector)

    with pytest.raises(ValueError, match="not eligible"):
        planner.plan(SceneConfig(background_id="bg_missing_file", seed=1))

    with pytest.raises(ValueError, match="not eligible"):
        planner.plan(SceneConfig(background_id="bg_invalid_mask", seed=1))


def test_environment_camera_and_explicit_flood_ratio_filtering(tmp_path: Path) -> None:
    catalog_path, _ = _build_test_catalog(tmp_path)
    selector = BackgroundSelector(catalog_path=catalog_path)
    planner = ScenePlanner(background_selector=selector)

    # Agricultural + aerial_drone hint selects bg_agri_01
    agri_scene = planner.plan(
        SceneConfig(
            environment="agricultural_region",
            camera_perspective="aerial_drone",
            seed=7,
            use_real_background=True,
        )
    )
    assert agri_scene.selected_background is not None
    assert agri_scene.selected_background.background_id == "bg_agri_01"

    # Flood ratio filter only applies when explicit min/max are provided
    high_ratio_scene = planner.plan(
        SceneConfig(
            environment="agricultural_region",
            seed=7,
            use_real_background=True,
            background_min_flood_ratio=0.50,
        )
    )
    assert high_ratio_scene.selected_background is not None
    assert high_ratio_scene.selected_background.background_id == "bg_urban_01"

    # Impossible flood ratio raises ValueError
    with pytest.raises(ValueError, match="flood_pixel_ratio"):
        planner.plan(
            SceneConfig(
                use_real_background=True,
                background_min_flood_ratio=0.95,
                seed=7,
            )
        )


def test_explicit_background_id_selection(tmp_path: Path) -> None:
    catalog_path, _ = _build_test_catalog(tmp_path)
    selector = BackgroundSelector(catalog_path=catalog_path)
    planner = ScenePlanner(background_selector=selector)

    scene = planner.plan(SceneConfig(background_id="bg_agri_01", seed=99))
    assert scene.selected_background is not None
    assert scene.selected_background.background_id == "bg_agri_01"

    with pytest.raises(ValueError, match="not found"):
        planner.plan(SceneConfig(background_id="nonexistent_bg", seed=99))


def test_backward_compatibility_procedural_when_disabled(tmp_path: Path) -> None:
    catalog_path, _ = _build_test_catalog(tmp_path)
    selector = BackgroundSelector(catalog_path=catalog_path)
    planner = ScenePlanner(background_selector=selector)

    scene = planner.plan(SceneConfig(environment="rural_village", seed=123))
    assert scene.selected_background is None
    assert scene.is_background_selection_only is False
    assert len(scene.objects) > 0
    assert len(scene.water_polygons) > 0
