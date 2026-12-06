from __future__ import annotations

import random

from PIL import Image, ImageEnhance, ImageFilter

from app.schemas.scene import DifficultyTransformConfig


def apply_difficulty_transforms(
    image: Image.Image,
    config: DifficultyTransformConfig,
    seed: int = 42,
) -> Image.Image:
    """Apply deterministic Pillow-based difficulty degradations while preserving dimensions."""
    orig_w, orig_h = image.size
    out = image.convert("RGB")

    # 1. Resolution reduction (downsample then upsample back to original dimensions)
    if config.downsample_factor < 1.0:
        dw = max(32, int(round(orig_w * config.downsample_factor)))
        dh = max(32, int(round(orig_h * config.downsample_factor)))
        out = out.resize((dw, dh), Image.Resampling.LANCZOS).resize(
            (orig_w, orig_h), Image.Resampling.BILINEAR
        )

    # 2. Blur
    if config.blur_radius > 0.0:
        out = out.filter(ImageFilter.GaussianBlur(radius=config.blur_radius))

    # 3. Brightness & Contrast
    if config.brightness_factor != 1.0:
        out = ImageEnhance.Brightness(out).enhance(config.brightness_factor)
    if config.contrast_factor != 1.0:
        out = ImageEnhance.Contrast(out).enhance(config.contrast_factor)

    # 4. Atmospheric haze overlay
    if config.haze_strength > 0.0:
        haze_layer = Image.new("RGB", (orig_w, orig_h), color=(205, 212, 220))
        out = Image.blend(out, haze_layer, alpha=config.haze_strength)

    # 5. Deterministic Gaussian-like pixel noise
    if config.noise_sigma > 0.0:
        rng = random.Random(seed + 7919)
        sigma = config.noise_sigma
        # Build a fast noise delta table for performance on 1024x768 CPU
        table_size = 4096
        deltas = [int(round(rng.gauss(0.0, sigma))) for _ in range(table_size)]
        px = out.load()
        idx = 0
        for y in range(orig_h):
            for x in range(orig_w):
                r, g, b = px[x, y]
                d0 = deltas[idx % table_size]
                d1 = deltas[(idx + 17) % table_size]
                d2 = deltas[(idx + 53) % table_size]
                px[x, y] = (
                    max(0, min(255, r + d0)),
                    max(0, min(255, g + d1)),
                    max(0, min(255, b + d2)),
                )
                idx += 1

    return out
