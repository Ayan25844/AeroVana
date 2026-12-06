from __future__ import annotations

"""Generate 3 reproducible flood-rescue compositing previews + before/after comparisons."""

import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.renderers.compositing_renderer import BoatCompositingRenderer, BoatPlacementSpec
from app.schemas.scene import SceneConfig
from app.services.scene_planner import ScenePlanner


SCENARIOS = [
    {
        "slug": "01_agricultural_flood",
        "title": "Agricultural Flood (aifloodsense_0051)",
        "background_id": "aifloodsense_0051",
        "placement": {
            "center_x": 0.58,
            "center_y": 0.45,
            "scale": 0.08,
            "rotation_deg": -18.0,
        },
    },
    {
        "slug": "02_residential_flood",
        "title": "Residential Flood (aifloodsense_0020)",
        "background_id": "aifloodsense_0020",
        "placement": {
            "center_x": 0.68,
            "center_y": 0.35,
            "scale": 0.075,
            "rotation_deg": 22.0,
        },
    },
    {
        "slug": "03_mixed_urban_flood",
        "title": "Mixed Urban Flood (aifloodsense_0008)",
        "background_id": "aifloodsense_0008",
        "placement": {
            "center_x": 0.46,
            "center_y": 0.57,
            "scale": 0.07,
            "rotation_deg": -12.0,
        },
    },
]


def _make_before_after_comparison(
    title: str,
    before_img: Image.Image,
    after_img: Image.Image,
    bbox: dict,
    out_path: Path,
) -> None:
    w, h = before_img.size
    pad = 16
    crop_pad = 64
    x0 = max(0, int(bbox["x"]) - crop_pad)
    y0 = max(0, int(bbox["y"]) - crop_pad)
    x1 = min(w, int(bbox["x"] + bbox["width"]) + crop_pad)
    y1 = min(h, int(bbox["y"] + bbox["height"]) + crop_pad)

    thumb_w, thumb_h = 480, 360
    zoom_w, zoom_h = 480, 320
    thumb_a = before_img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
    thumb_b = after_img.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
    crop_a = before_img.crop((x0, y0, x1, y1)).resize((zoom_w, zoom_h), Image.Resampling.NEAREST)
    crop_b = after_img.crop((x0, y0, x1, y1)).resize((zoom_w, zoom_h), Image.Resampling.NEAREST)

    canvas_w = pad * 3 + thumb_w * 2
    canvas_h = 46 + thumb_h + 36 + zoom_h + pad * 2
    sheet = Image.new("RGB", (canvas_w, canvas_h), (22, 26, 34))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    draw.text((pad, 14), f"{title} — BEFORE (Raw Alpha Paste)", fill=(235, 240, 248), font=font)
    draw.text(
        (pad * 2 + thumb_w, 14),
        "AFTER (Colour Match + Directional Shadow + Waterline)",
        fill=(235, 240, 248),
        font=font,
    )
    sheet.paste(thumb_a, (pad, 40))
    sheet.paste(thumb_b, (pad * 2 + thumb_w, 40))

    zoom_y = 40 + thumb_h + 14
    draw.text((pad, zoom_y), "Zoom BEFORE", fill=(190, 200, 215), font=font)
    draw.text((pad * 2 + thumb_w, zoom_y), "Zoom AFTER", fill=(190, 200, 215), font=font)
    sheet.paste(crop_a, (pad, zoom_y + 20))
    sheet.paste(crop_b, (pad * 2 + thumb_w, zoom_y + 20))

    sheet.save(out_path, format="PNG")


def main() -> int:
    settings = get_settings()
    out_dir = settings.datasets_dir / "curated" / "compositing_previews"
    out_dir.mkdir(parents=True, exist_ok=True)

    planner = ScenePlanner()
    renderer = BoatCompositingRenderer()

    for item in SCENARIOS:
        slug = item["slug"]
        bg_id = item["background_id"]
        coords = item["placement"]

        scene = planner.plan(SceneConfig(background_id=bg_id, seed=42))

        before_spec = BoatPlacementSpec(
            center_x=coords["center_x"],
            center_y=coords["center_y"],
            scale=coords["scale"],
            rotation_deg=coords["rotation_deg"],
            feather_px=0.0,
            enable_shadow=False,
            enable_color_match=False,
            submersion_ratio=0.0,
            enable_water_effects=False,
        )
        after_spec = BoatPlacementSpec(
            center_x=coords["center_x"],
            center_y=coords["center_y"],
            scale=coords["scale"],
            rotation_deg=coords["rotation_deg"],
            feather_px=1.0,
            enable_shadow=True,
            shadow_angle_deg=135.0,
            shadow_distance_px=5.0,
            shadow_opacity=0.32,
            enable_color_match=True,
            color_match_strength=0.50,
            submersion_ratio=0.22,
            waterline_blend_px=3,
            enable_water_effects=True,
        )

        before_res = renderer.composite(scene, placement=before_spec)
        after_res = renderer.composite(scene, placement=after_spec)

        preview_img = out_dir / f"{slug}_preview.png"
        preview_json = out_dir / f"{slug}_preview.json"
        vis_mask_path = out_dir / f"{slug}_visible_mask.png"
        orig_mask_path = out_dir / f"{slug}_original_mask.png"
        comp_path = out_dir / f"{slug}_comparison.png"

        after_res.image.save(preview_img, format="PNG")
        after_res.visible_mask.save(vis_mask_path, format="PNG")
        after_res.original_mask.save(orig_mask_path, format="PNG")

        ann_dict = after_res.annotations[0].model_dump()
        _make_before_after_comparison(
            item["title"],
            before_res.image,
            after_res.image,
            ann_dict["bounding_box"],
            comp_path,
        )

        payload = {
            "scenario": slug,
            "title": item["title"],
            "background_id": after_res.background_id,
            "background_image_path": after_res.background_image_path,
            "human_review_status": scene.selected_background.human_review_status,
            "compositing_approved": scene.selected_background.compositing_approved,
            "preview_image_path": str(preview_img),
            "comparison_image_path": str(comp_path),
            "original_mask_path": str(orig_mask_path),
            "visible_mask_path": str(vis_mask_path),
            "width": after_res.width,
            "height": after_res.height,
            "annotations": [ann_dict],
        }
        preview_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(
            f"[{slug}] bg={bg_id} vis={ann_dict['visibility']} "
            f"ratio={ann_dict['visibility_ratio']} bbox={ann_dict['bounding_box']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
