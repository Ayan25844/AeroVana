from __future__ import annotations

"""CLI to preview compositing one rescue boat onto a SelectedBackground."""

import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.renderers.compositing_renderer import BoatCompositingRenderer, BoatPlacementSpec
from app.schemas.scene import SceneConfig
from app.services.scene_planner import ScenePlanner


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Composite one rescue boat onto a selected real flood background."
    )
    parser.add_argument("--background-id", required=True, help="Target background ID from catalog.")
    parser.add_argument("--center-x", type=float, default=0.5, help="Normalized center X [0, 1].")
    parser.add_argument("--center-y", type=float, default=0.5, help="Normalized center Y [0, 1].")
    parser.add_argument("--scale", type=float, default=0.10, help="Boat width as fraction of background width.")
    parser.add_argument("--rotation", type=float, default=0.0, help="Rotation in degrees.")
    parser.add_argument("--shadow", action="store_true", help="Enable soft drop shadow.")
    parser.add_argument("--color-match", action="store_true", help="Enable local brightness matching.")
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    out_dir = args.output_dir or (
        settings.datasets_dir / "curated" / "compositing_previews"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    planner = ScenePlanner()
    scene = planner.plan(SceneConfig(background_id=args.background_id, seed=42))

    spec = BoatPlacementSpec(
        center_x=args.center_x,
        center_y=args.center_y,
        scale=args.scale,
        rotation_deg=args.rotation,
        enable_shadow=args.shadow,
        enable_color_match=args.color_match,
    )
    renderer = BoatCompositingRenderer()
    result = renderer.composite(scene, placement=spec)

    img_out = out_dir / f"{args.background_id}_boat_preview.png"
    ann_out = out_dir / f"{args.background_id}_boat_preview.json"

    result.image.save(img_out, format="PNG")
    payload = {
        "background_id": result.background_id,
        "background_image_path": result.background_image_path,
        "preview_image_path": str(img_out),
        "width": result.width,
        "height": result.height,
        "annotations": [a.model_dump() for a in result.annotations],
    }
    ann_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"Preview image: {img_out}")
    print(f"Annotation JSON: {ann_out}")
    print(json.dumps(payload["annotations"][0], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
