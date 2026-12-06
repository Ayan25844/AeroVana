from __future__ import annotations

"""Standalone CLI to generate one reproducible flood-rescue boat image via Cloudflare FLUX.2 Klein 4B."""

import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.providers.image.cloudflare_flux_provider import (
    CloudflareFluxProvider,
    FluxGenerationRequest,
)


DEFAULT_BOAT_PROMPT = (
    "Aerial oblique photograph of a single realistic orange inflatable flood-rescue boat "
    "floating on murky brown floodwater, captured from a drone perspective. "
    "Detailed rubberized fabric texture, reinforced hull seams, dark rub-rails, benches, "
    "and a small rear outboard motor. Natural overcast daylight, realistic soft shadows, "
    "waterline reflections, and gentle water ripples around the hull. "
    "The boat is the main subject, fully visible, centered and isolated against realistic floodwater. "
    "Natural photographic colours, sharp aerial photography, no illustration, no vector art, "
    "no cartoon appearance, no flat geometric shapes."
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate one reproducible boat image using Cloudflare Workers AI FLUX.2 Klein 4B."
    )
    parser.add_argument("--prompt", default=DEFAULT_BOAT_PROMPT)
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--guidance", type=float, default=3.5)
    parser.add_argument("--reference-image", type=Path, default=None, help="Optional reference image for image-to-image editing.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Override output directory.")
    parser.add_argument("--output-name", default=None, help="Base filename without extension.")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwriting an existing output.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    settings = get_settings()
    out_dir = args.output_dir or (
        settings.datasets_dir / "curated" / "compositing_previews" / "cloudflare_test"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    base_name = args.output_name or f"flux2_klein_boat_seed{args.seed}"
    image_path = out_dir / f"{base_name}.png"
    meta_path = out_dir / f"{base_name}.json"

    if (image_path.exists() or meta_path.exists()) and not args.overwrite:
        raise FileExistsError(
            f"Refusing to overwrite existing output '{image_path}'. "
            "Pass --output-name or --overwrite explicitly."
        )

    provider = CloudflareFluxProvider()
    ref_paths = [args.reference_image] if args.reference_image is not None else []
    req = FluxGenerationRequest(
        prompt=args.prompt,
        width=args.width,
        height=args.height,
        seed=args.seed,
        guidance=args.guidance,
        reference_image_paths=ref_paths,
    )
    result = provider.generate(req)

    # Save validated image bytes (using actual extension if non-PNG, or PNG)
    if result.image_format == "JPEG":
        image_path = out_dir / f"{base_name}.jpg"
    image_path.write_bytes(result.image_bytes)

    metadata = {
        "provider": result.provider,
        "model_id": result.model_id,
        "prompt": result.prompt,
        "source_image": str(args.reference_image) if args.reference_image else None,
        "seed": result.seed,
        "guidance": result.guidance,
        "width": result.width,
        "height": result.height,
        "image_format": result.image_format,
        "generated_at": result.generated_at,
        "image_path": str(image_path),
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Generated image: {image_path}")
    print(f"Metadata JSON:   {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
