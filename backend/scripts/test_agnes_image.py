from __future__ import annotations

"""Standalone CLI for one Agnes Image 2.5 Flash image-editing experiment."""

import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.datasets.background_metadata import BackgroundMetadataCatalog
from app.providers.image.agnes_image_provider import (
    AgnesEditRequest,
    AgnesImageProvider,
)


AGNES_EDIT_PROMPT = (
    "Edit the supplied real aerial flood photograph. Add exactly one small, photorealistic "
    "orange rescue boat naturally situated in the flooded water, with realistic perspective, "
    "scale, lighting, muddy-water interaction, subtle wake and reflections. The boat must look "
    "physically present in the original photograph, not like a pasted illustration or graphic. "
    "Preserve the original buildings, agricultural landscape, floodwater, camera viewpoint, "
    "image composition, and all existing scene details. Do not add people, additional boats, "
    "text, labels, or invented buildings. Do not stylize the photograph. Maintain documentary "
    "aerial photography realism."
)


def _resolve_default_input_image() -> Path:
    settings = get_settings()
    direct_path = settings.datasets_dir / "curated" / "images" / "aifloodsense_0051.jpg"
    if direct_path.is_file():
        return direct_path
    catalog_path = settings.datasets_dir / "curated" / "background_metadata.json"
    if catalog_path.is_file():
        catalog = BackgroundMetadataCatalog.load(catalog_path)
        for entry in catalog.entries:
            if entry.background_id == "aifloodsense_0051":
                return Path(entry.local_path)
    return direct_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run one Agnes Image 2.5 Flash image-editing experiment."
    )
    parser.add_argument(
        "--input-image",
        type=Path,
        default=None,
        help="Input image path (defaults to aifloodsense_0051).",
    )
    parser.add_argument("--prompt", default=AGNES_EDIT_PROMPT)
    parser.add_argument("--resolution", default="1K")
    parser.add_argument("--aspect-ratio", default="4:3")
    parser.add_argument("--output-dir", type=Path, default=None, help="Override output directory.")
    parser.add_argument("--output-name", default="agnes_aifloodsense_0051_edit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    input_path = args.input_image or _resolve_default_input_image()
    out_dir = args.output_dir or (
        settings.datasets_dir / "curated" / "compositing_previews" / "agnes_test"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    meta_path = out_dir / f"{args.output_name}.json"
    png_path = out_dir / f"{args.output_name}.png"
    jpg_path = out_dir / f"{args.output_name}.jpg"
    if meta_path.exists() or png_path.exists() or jpg_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing Agnes output in '{out_dir}'. "
            "Pass a distinct --output-name."
        )

    provider = AgnesImageProvider()
    req = AgnesEditRequest(
        prompt=args.prompt,
        image_path=input_path,
        resolution=args.resolution,
        aspect_ratio=args.aspect_ratio,
        response_format="b64_json",
    )
    result = provider.edit_image(req)

    ext = ".jpg" if result.image_format == "JPEG" else ".png"
    image_out = out_dir / f"{args.output_name}{ext}"
    image_out.write_bytes(result.image_bytes)

    metadata = {
        "provider": result.provider,
        "model": result.model_id,
        "input_filename": result.input_filename,
        "input_path": str(input_path),
        "prompt": result.prompt,
        "resolution": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "request_timestamp": result.generated_at,
        "output_dimensions": {"width": result.width, "height": result.height},
        "image_format": result.image_format,
        "output_image_path": str(image_out),
        "response_metadata": result.response_metadata,
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Edited image saved: {image_out}")
    print(f"Metadata JSON saved: {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
