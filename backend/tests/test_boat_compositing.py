from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
import pytest

from app.datasets.background_metadata import (
    BackgroundMetadata,
    BackgroundMetadataCatalog,
    MaskMetrics,
)
from app.datasets.background_selector import BackgroundSelector
from app.renderers.base import PlannedScene
from app.renderers.compositing_renderer import (
    BoatCompositingRenderer,
    BoatPlacementSpec,
)
from app.renderers.procedural_flood_renderer import ProceduralFloodRenderer
from app.schemas.scene import SceneConfig
from app.services.scene_planner import ScenePlanner


def _make_background_and_catalog(tmp_path: Path) -> tuple[Path, Path]:
    bg_path = tmp_path / "bg_001.jpg"
    Image.new("RGB", (1000, 800), color=(60, 95, 110)).save(bg_path, format="JPEG")

    catalog = BackgroundMetadataCatalog(
        generated_at="2026-12-06T00:00:00+00:00",
        manifest_path=str(tmp_path / "manifest.json"),
        total_backgrounds=1,
        entries=[
            BackgroundMetadata(
                background_id="bg_001",
                source_dataset="aifloodsense",
                original_filename="bg_001.jpg",
                local_path=str(bg_path),
                image_exists=True,
                width=1000,
                height=800,
                sha256="sha1",
                licence_name="CC BY 4.0",
                mask_metrics=MaskMetrics(validation_status="valid", flood_pixel_ratio=0.5),
            )
        ],
    )
    catalog_path = tmp_path / "background_metadata.json"
    catalog.save(catalog_path)
    return bg_path, catalog_path


def _make_boat_asset(tmp_path: Path) -> Path:
    boat_path = tmp_path / "boat.png"
    img = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([20, 20, 180, 80], fill=(230, 80, 30, 255))
    img.save(boat_path, format="PNG")
    return boat_path


def test_composite_boat_onto_selected_background(tmp_path: Path) -> None:
    bg_path, catalog_path = _make_background_and_catalog(tmp_path)
    boat_path = _make_boat_asset(tmp_path)

    bg_bytes_before = bg_path.read_bytes()
    cat_bytes_before = catalog_path.read_bytes()

    planner = ScenePlanner(background_selector=BackgroundSelector(catalog_path=catalog_path))
    scene = planner.plan(SceneConfig(background_id="bg_001", seed=42))

    renderer = BoatCompositingRenderer(boat_asset_path=boat_path)
    result = renderer.composite(
        scene,
        placement=BoatPlacementSpec(
            center_x=0.6,
            center_y=0.5,
            scale=0.15,
            rotation_deg=0.0,
            feather_px=0.0,
        ),
    )

    assert result.image.mode == "RGB"
    assert result.image.size == (1000, 800)
    assert result.background_id == "bg_001"
    assert len(result.annotations) == 1

    ann = result.annotations[0]
    assert ann.object_class == "rescue_boat"
    # 15% of 1000px = 150px wide; boat rectangle occupies [20..180] of 200 -> 80% = 120px wide
    assert 115 <= ann.bounding_box.width <= 125
    assert 0.55 <= ann.center.x <= 0.65
    assert 0.45 <= ann.center.y <= 0.55

    # Original background and metadata remain untouched
    assert bg_path.read_bytes() == bg_bytes_before
    assert catalog_path.read_bytes() == cat_bytes_before


def test_rotated_and_edge_clamped_bounding_box(tmp_path: Path) -> None:
    _, catalog_path = _make_background_and_catalog(tmp_path)
    boat_path = _make_boat_asset(tmp_path)

    planner = ScenePlanner(background_selector=BackgroundSelector(catalog_path=catalog_path))
    scene = planner.plan(SceneConfig(background_id="bg_001", seed=1))
    renderer = BoatCompositingRenderer(boat_asset_path=boat_path)

    # Rotated 45 degrees near right edge
    result = renderer.composite(
        scene,
        placement=BoatPlacementSpec(
            center_x=0.98,
            center_y=0.5,
            scale=0.20,
            rotation_deg=45.0,
            enable_shadow=True,
            enable_color_match=True,
        ),
    )
    ann = result.annotations[0]
    nb = ann.normalized_bounding_box
    assert 0.0 <= nb.x <= 1.0
    assert 0.0 <= nb.y <= 1.0
    assert nb.x + nb.width <= 1.0 + 1e-6
    assert nb.y + nb.height <= 1.0 + 1e-6
    assert ann.bounding_box.x + ann.bounding_box.width <= 1000.0


def test_error_when_selected_background_or_asset_missing(tmp_path: Path) -> None:
    _, catalog_path = _make_background_and_catalog(tmp_path)
    planner = ScenePlanner(background_selector=BackgroundSelector(catalog_path=catalog_path))

    # Procedural scene without selected_background
    proc_scene: PlannedScene = planner.plan(SceneConfig(seed=10))
    renderer = BoatCompositingRenderer(boat_asset_path=_make_boat_asset(tmp_path))
    with pytest.raises(ValueError, match="selected_background"):
        renderer.composite(proc_scene)

    # Missing boat asset
    bg_scene = planner.plan(SceneConfig(background_id="bg_001", seed=10))
    missing_renderer = BoatCompositingRenderer(boat_asset_path=tmp_path / "missing_boat.png")
    with pytest.raises(FileNotFoundError, match="Local boat asset"):
        missing_renderer.composite(bg_scene)

    # Backward compatibility: procedural renderer still renders procedural scene
    proc_img = ProceduralFloodRenderer().render(proc_scene)
    assert proc_img.mode == "RGB"
    assert proc_img.size == (proc_scene.width, proc_scene.height)


def test_water_submersion_visible_mask_and_background_preservation(tmp_path: Path) -> None:
    bg_path = tmp_path / "bg_flood.jpg"
    Image.new("RGB", (640, 480), color=(70, 95, 90)).save(bg_path, format="JPEG")

    # Verified AIFloodSense mask: bottom half is flood (255), top half is dry background (0)
    mask_path = tmp_path / "bg_flood_mask.png"
    mask = Image.new("L", (640, 480), color=0)
    mask.paste(255, (0, 240, 640, 480))
    mask.save(mask_path, format="PNG")

    catalog = BackgroundMetadataCatalog(
        generated_at="2026-12-06T00:00:00+00:00",
        manifest_path=str(tmp_path / "manifest.json"),
        total_backgrounds=1,
        entries=[
            BackgroundMetadata(
                background_id="bg_flood",
                source_dataset="aifloodsense",
                original_filename="bg_flood.jpg",
                local_path=str(bg_path),
                image_exists=True,
                width=640,
                height=480,
                sha256="sha_f",
                licence_name="CC BY 4.0",
                mask_metrics=MaskMetrics(
                    validation_status="valid",
                    mask_path=str(mask_path),
                    flood_pixel_ratio=0.5,
                ),
            )
        ],
    )
    catalog_path = tmp_path / "background_metadata.json"
    catalog.save(catalog_path)

    planner = ScenePlanner(background_selector=BackgroundSelector(catalog_path=catalog_path))
    scene = planner.plan(SceneConfig(background_id="bg_flood", seed=1))
    renderer = BoatCompositingRenderer(boat_asset_path=_make_boat_asset(tmp_path))

    # Place boat entirely inside the flooded lower half (center_y=0.75) with 40% submersion
    result = renderer.composite(
        scene,
        placement=BoatPlacementSpec(
            center_x=0.5,
            center_y=0.75,
            scale=0.20,
            feather_px=0.0,
            enable_shadow=False,
            enable_color_match=True,
            submersion_ratio=0.40,
            waterline_blend_px=2,
            enable_water_effects=True,
        ),
    )

    ann = result.annotations[0]
    assert ann.visibility == "partially_visible"
    assert ann.occlusion in ("partial", "heavy")
    assert 0.40 <= ann.visibility_ratio <= 0.75
    assert ann.visible_pixel_count < ann.original_pixel_count
    assert ann.submerged_pixel_count == ann.original_pixel_count - ann.visible_pixel_count

    # Bounding box must match visible_mask, not original_mask
    vis_bbox = result.visible_mask.getbbox()
    orig_bbox = result.original_mask.getbbox()
    assert vis_bbox is not None and orig_bbox is not None
    assert vis_bbox[3] < orig_bbox[3]
    assert ann.bounding_box.height == float(vis_bbox[3] - vis_bbox[1])

    # Background pixels far outside the compositing region remain unchanged
    with Image.open(bg_path) as raw_bg:
        orig_bg = raw_bg.convert("RGB")
    assert result.image.getpixel((10, 10)) == orig_bg.getpixel((10, 10))
    assert result.image.getpixel((600, 100)) == orig_bg.getpixel((600, 100))

    # Fully submerged boat must not be treated as visible
    with pytest.raises(ValueError, match="fully submerged"):
        renderer.composite(
            scene,
            placement=BoatPlacementSpec(
                center_x=0.5,
                center_y=0.75,
                scale=0.20,
                submersion_ratio=1.0,
                waterline_blend_px=0,
            ),
        )
