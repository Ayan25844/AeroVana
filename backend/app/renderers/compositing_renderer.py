from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from pydantic import BaseModel, Field

from app.core.config import BASE_DIR
from app.renderers.base import PlannedScene
from app.schemas.task import (
    BoundingBox,
    EntityVisibility,
    NormalizedBoundingBox,
    NormalizedPoint,
    OcclusionLevel,
)


DEFAULT_BOAT_ASSET_PATH = BASE_DIR / "app" / "assets" / "rescue_boat.png"
AIFLOODSENSE_FLOOD_CLASS = 255


class BoatPlacementSpec(BaseModel):
    """Normalized placement, blending, and water-interaction parameters."""

    center_x: float = Field(default=0.5, ge=0.0, le=1.0)
    center_y: float = Field(default=0.5, ge=0.0, le=1.0)
    scale: float = Field(default=0.10, gt=0.01, le=0.80)
    rotation_deg: float = Field(default=0.0, ge=-360.0, le=360.0)
    feather_px: float = Field(default=1.0, ge=0.0, le=8.0)

    # Phase 2: appearance & directional shadow
    enable_shadow: bool = False
    shadow_angle_deg: float = Field(default=135.0, ge=-360.0, le=360.0)
    shadow_distance_px: float = Field(default=5.0, ge=0.0, le=30.0)
    shadow_opacity: float = Field(default=0.32, ge=0.0, le=1.0)
    enable_color_match: bool = False
    color_match_strength: float = Field(default=0.50, ge=0.0, le=1.0)

    # Phase 3: AIFloodSense flood-mask (class 255) water interaction
    submersion_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    waterline_blend_px: int = Field(default=3, ge=0, le=16)
    enable_water_effects: bool = False


class CompositedObjectAnnotation(BaseModel):
    """Ground-truth annotation derived strictly from the final visible object mask."""

    entity_id: str
    object_class: str = "rescue_boat"
    background_id: str
    bounding_box: BoundingBox
    normalized_bounding_box: NormalizedBoundingBox
    center: NormalizedPoint
    visibility: EntityVisibility = "visible"
    occlusion: OcclusionLevel = "none"
    visibility_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    original_pixel_count: int = Field(default=0, ge=0)
    visible_pixel_count: int = Field(default=0, ge=0)
    submerged_pixel_count: int = Field(default=0, ge=0)
    placement: BoatPlacementSpec


@dataclass
class CompositingResult:
    """Output of compositing a rescue boat onto a SelectedBackground."""

    image: Image.Image
    background_id: str
    background_image_path: str
    width: int
    height: int
    annotations: list[CompositedObjectAnnotation]
    original_mask: Image.Image
    visible_mask: Image.Image


def _get_flattened_pixels(img: Image.Image) -> list:
    getter = getattr(img, "get_flattened_data", img.getdata)
    return list(getter())


def _feather_alpha(rgba: Image.Image, radius: float) -> Image.Image:
    if radius <= 0.0:
        return rgba
    r, g, b, a = rgba.split()
    blurred_a = a.filter(ImageFilter.GaussianBlur(radius=radius))
    softened_a = Image.composite(blurred_a, a, a.point(lambda v: 255 if v < 245 else 0))
    return Image.merge("RGBA", (r, g, b, softened_a))


def _sample_background_stats(
    bg_rgba: Image.Image, center_px: tuple[int, int], radius_px: int = 56
) -> tuple[tuple[float, float, float], float]:
    cx, cy = center_px
    box = (
        max(0, cx - radius_px),
        max(0, cy - radius_px),
        min(bg_rgba.width, cx + radius_px),
        min(bg_rgba.height, cy + radius_px),
    )
    patch = bg_rgba.crop(box).convert("RGB")
    pixels = _get_flattened_pixels(patch)
    if not pixels:
        return (128.0, 128.0, 128.0), 32.0
    n = len(pixels)
    mr = sum(p[0] for p in pixels) / n
    mg = sum(p[1] for p in pixels) / n
    mb = sum(p[2] for p in pixels) / n
    lumas = [0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] for p in pixels]
    ml = sum(lumas) / n
    std_l = math.sqrt(sum((l - ml) ** 2 for l in lumas) / n)
    return (mr, mg, mb), std_l


def _match_masked_appearance(
    boat_rgba: Image.Image,
    bg_rgba: Image.Image,
    center_px: tuple[int, int],
    strength: float,
) -> Image.Image:
    """Match brightness, contrast, and colour tint on opaque foreground pixels only."""
    if strength <= 0.0:
        return boat_rgba

    (bg_r, bg_g, bg_b), bg_std = _sample_background_stats(bg_rgba, center_px)
    bg_luma = 0.299 * bg_r + 0.587 * bg_g + 0.114 * bg_b

    rgba_pixels = _get_flattened_pixels(boat_rgba)
    fg_pixels = [p for p in rgba_pixels if p[3] > 10]
    if not fg_pixels:
        return boat_rgba

    n = len(fg_pixels)
    fg_r = sum(p[0] for p in fg_pixels) / n
    fg_g = sum(p[1] for p in fg_pixels) / n
    fg_b = sum(p[2] for p in fg_pixels) / n
    fg_luma = max(1.0, 0.299 * fg_r + 0.587 * fg_g + 0.114 * fg_b)

    # Contrast adjustment based on local background luma variance
    contrast_factor = max(0.85, min(1.15, 0.90 + (bg_std / 64.0) * 0.20))
    # Per-channel brightness & colour-temperature scaling, clamped safely
    luma_ratio = bg_luma / fg_luma
    scale_r = max(0.75, min(1.22, ((bg_r / max(1.0, fg_r)) * 0.35 + luma_ratio * 0.65)))
    scale_g = max(0.75, min(1.22, ((bg_g / max(1.0, fg_g)) * 0.35 + luma_ratio * 0.65)))
    scale_b = max(0.75, min(1.22, ((bg_b / max(1.0, fg_b)) * 0.35 + luma_ratio * 0.65)))

    # Blend towards target scale by strength
    sr = 1.0 + (scale_r - 1.0) * strength
    sg = 1.0 + (scale_g - 1.0) * strength
    sb = 1.0 + (scale_b - 1.0) * strength

    r, g, b, a = boat_rgba.split()
    rgb_contrast = ImageEnhance.Contrast(Image.merge("RGB", (r, g, b))).enhance(
        1.0 + (contrast_factor - 1.0) * strength
    )
    cr, cg, cb = rgb_contrast.split()
    cr = cr.point(lambda v: max(0, min(255, int(round(v * sr)))))
    cg = cg.point(lambda v: max(0, min(255, int(round(v * sg)))))
    cb = cb.point(lambda v: max(0, min(255, int(round(v * sb)))))
    return Image.merge("RGBA", (cr, cg, cb, a))


def _load_verified_flood_mask(mask_path: Optional[str], width: int, height: int) -> Optional[Image.Image]:
    if not mask_path:
        return None
    p = Path(mask_path)
    if not p.is_file():
        return None
    with Image.open(p) as raw:
        if raw.size != (width, height) or raw.mode not in ("L", "P", "1"):
            return None
        return raw.convert("L")


def _apply_water_interaction(
    boat_layer: Image.Image,
    bg_rgba: Image.Image,
    flood_mask: Optional[Image.Image],
    orig_bbox: tuple[int, int, int, int],
    submersion_ratio: float,
    blend_px: int,
    enable_water_effects: bool,
    center_px: tuple[int, int],
) -> tuple[Image.Image, Optional[Image.Image]]:
    """Apply partial submersion & waterline blending strictly over verified flood pixels (255)."""
    if flood_mask is None or (submersion_ratio <= 0.0 and not enable_water_effects):
        return boat_layer, None

    x0, y0, x1, y1 = orig_bbox
    boat_h = max(1, y1 - y0)
    waterline_y = y1 - submersion_ratio * boat_h

    w, h = boat_layer.size
    boat_px = boat_layer.load()
    flood_px = flood_mask.load()
    (bg_r, bg_g, bg_b), _ = _sample_background_stats(bg_rgba, center_px)
    water_rgb = (int(bg_r), int(bg_g), int(bg_b))

    if submersion_ratio > 0.0:
        for y in range(max(0, int(math.floor(waterline_y))), y1):
            for x in range(x0, x1):
                if flood_px[x, y] != AIFLOODSENSE_FLOOD_CLASS:
                    continue
                r, g, b, a = boat_px[x, y]
                if a <= 10:
                    continue
                depth = y - waterline_y
                if blend_px > 0 and depth < blend_px:
                    # Smooth waterline transition + subtle water-colour tint
                    t = max(0.0, min(1.0, depth / float(blend_px)))
                    nr = int(round(r * (1.0 - 0.45 * t) + water_rgb[0] * (0.45 * t)))
                    ng = int(round(g * (1.0 - 0.45 * t) + water_rgb[1] * (0.45 * t)))
                    nb = int(round(b * (1.0 - 0.45 * t) + water_rgb[2] * (0.45 * t)))
                    na = int(round(a * (1.0 - t)))
                    boat_px[x, y] = (nr, ng, nb, na)
                else:
                    # Submerged below waterline
                    boat_px[x, y] = (r, g, b, 0)

    wake_layer: Optional[Image.Image] = None
    if enable_water_effects:
        wake_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        wake_draw = ImageDraw.Draw(wake_layer, "RGBA")
        # Subtle pale water-ripple arcs around the waterline clipped to flood pixels
        ry = int(round(waterline_y)) if submersion_ratio > 0.0 else y1 - 2
        pad_x = max(4, int((x1 - x0) * 0.10))
        pad_y = max(3, int(boat_h * 0.14))
        ripple_box = [max(0, x0 - pad_x), max(0, ry - pad_y), min(w - 1, x1 + pad_x), min(h - 1, ry + pad_y)]
        wake_color = (min(255, water_rgb[0] + 55), min(255, water_rgb[1] + 55), min(255, water_rgb[2] + 50), 95)
        wake_draw.arc(ripple_box, start=5, end=175, fill=wake_color, width=2)
        wake_layer = wake_layer.filter(ImageFilter.GaussianBlur(radius=1.0))

        # Mask wake strictly to flood pixels
        wake_px = wake_layer.load()
        for y in range(max(0, ripple_box[1] - 3), min(h, ripple_box[3] + 4)):
            for x in range(max(0, ripple_box[0] - 3), min(w, ripple_box[2] + 4)):
                if flood_px[x, y] != AIFLOODSENSE_FLOOD_CLASS:
                    wake_px[x, y] = (0, 0, 0, 0)

    return boat_layer, wake_layer


class BoatCompositingRenderer:
    """Composites a local transparent rescue boat PNG onto a SelectedBackground."""

    name = "boat_compositor"
    model_name = "boat-compositor-v2"

    def __init__(self, boat_asset_path: Optional[Path] = None):
        self.boat_asset_path = boat_asset_path or DEFAULT_BOAT_ASSET_PATH

    def render(
        self,
        scene: PlannedScene,
        placement: Optional[BoatPlacementSpec] = None,
    ) -> Image.Image:
        return self.composite(scene, placement=placement).image

    def composite(
        self,
        scene: PlannedScene,
        placement: Optional[BoatPlacementSpec] = None,
    ) -> CompositingResult:
        if scene.selected_background is None:
            raise ValueError(
                "BoatCompositingRenderer requires scene.selected_background to be set."
            )

        bg_meta = scene.selected_background
        bg_path = Path(bg_meta.image_path)
        if not bg_path.is_file():
            raise FileNotFoundError(f"Selected background image not found: {bg_path}")
        if not self.boat_asset_path.is_file():
            raise FileNotFoundError(f"Local boat asset not found: {self.boat_asset_path}")

        spec = placement or BoatPlacementSpec()

        with Image.open(bg_path) as raw_bg:
            bg_rgba = raw_bg.convert("RGBA")
        bg_w, bg_h = bg_rgba.size

        with Image.open(self.boat_asset_path) as raw_boat:
            boat_rgba = raw_boat.convert("RGBA")

        # 1. Scale boat proportionally to background width
        target_w = max(16, int(round(bg_w * spec.scale)))
        aspect = boat_rgba.height / max(1, boat_rgba.width)
        target_h = max(8, int(round(target_w * aspect)))
        boat_scaled = boat_rgba.resize((target_w, target_h), Image.Resampling.LANCZOS)

        # 2. Rotate with expand=True so no hull corners are clipped
        if spec.rotation_deg != 0.0:
            boat_transformed = boat_scaled.rotate(
                spec.rotation_deg,
                resample=Image.Resampling.BICUBIC,
                expand=True,
            )
        else:
            boat_transformed = boat_scaled

        # 3. Masked brightness, contrast, and colour matching + edge feathering
        cx_px = int(round(spec.center_x * bg_w))
        cy_px = int(round(spec.center_y * bg_h))
        if spec.enable_color_match:
            boat_transformed = _match_masked_appearance(
                boat_transformed, bg_rgba, (cx_px, cy_px), spec.color_match_strength
            )
        if spec.feather_px > 0.0:
            boat_transformed = _feather_alpha(boat_transformed, spec.feather_px)

        # 4. Place boat onto a transparent canvas of exact background size
        paste_x = cx_px - boat_transformed.width // 2
        paste_y = cy_px - boat_transformed.height // 2

        boat_layer = Image.new("RGBA", (bg_w, bg_h), (0, 0, 0, 0))
        boat_layer.paste(boat_transformed, (paste_x, paste_y), boat_transformed)

        # 5. Preserve original object mask BEFORE water submersion/occlusion
        original_mask = boat_layer.split()[3].point(lambda v: 255 if v > 10 else 0, mode="L")
        orig_bbox = original_mask.getbbox()
        if orig_bbox is None:
            raise ValueError("Composited boat lies completely outside the background canvas.")
        original_pixel_count = _get_flattened_pixels(original_mask).count(255)

        # 6. Water interaction (partial submersion, waterline blending, ripple wake)
        flood_mask = _load_verified_flood_mask(bg_meta.mask_path, bg_w, bg_h)
        boat_layer, wake_layer = _apply_water_interaction(
            boat_layer=boat_layer,
            bg_rgba=bg_rgba,
            flood_mask=flood_mask,
            orig_bbox=orig_bbox,
            submersion_ratio=spec.submersion_ratio,
            blend_px=spec.waterline_blend_px,
            enable_water_effects=spec.enable_water_effects,
            center_px=(cx_px, cy_px),
        )

        # 7. Final visible object mask & ground-truth metrics
        visible_mask = boat_layer.split()[3].point(lambda v: 255 if v > 10 else 0, mode="L")
        vis_bbox = visible_mask.getbbox()
        visible_pixel_count = _get_flattened_pixels(visible_mask).count(255)
        if vis_bbox is None or visible_pixel_count == 0:
            raise ValueError(
                "Composited boat is fully submerged or occluded (0 visible pixels)."
            )

        submerged_pixel_count = max(0, original_pixel_count - visible_pixel_count)
        visibility_ratio = round(
            min(1.0, visible_pixel_count / max(1, original_pixel_count)), 4
        )
        if visibility_ratio >= 0.95:
            visibility: EntityVisibility = "visible"
            occlusion: OcclusionLevel = "none"
        elif visibility_ratio >= 0.50:
            visibility = "partially_visible"
            occlusion = "partial"
        else:
            visibility = "partially_visible"
            occlusion = "heavy"

        x0, y0, x1, y1 = vis_bbox
        box_w = x1 - x0
        box_h = y1 - y0

        # 8. Composite shadow -> wake -> visible boat onto background copy
        canvas = bg_rgba.copy()
        if spec.enable_shadow and spec.shadow_opacity > 0.0:
            shadow_alpha = boat_layer.split()[3].point(
                lambda v: int(round(v * spec.shadow_opacity))
            )
            shadow_layer = Image.new("RGBA", (bg_w, bg_h), (12, 18, 22, 0))
            shadow_layer.putalpha(shadow_alpha)
            shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=3.0))
            rad = math.radians(spec.shadow_angle_deg)
            dx = int(round(math.cos(rad) * spec.shadow_distance_px))
            dy = int(round(math.sin(rad) * spec.shadow_distance_px))
            offset_shadow = Image.new("RGBA", (bg_w, bg_h), (0, 0, 0, 0))
            offset_shadow.paste(shadow_layer, (dx, dy))
            canvas = Image.alpha_composite(canvas, offset_shadow)

        if wake_layer is not None:
            canvas = Image.alpha_composite(canvas, wake_layer)

        canvas = Image.alpha_composite(canvas, boat_layer)

        annotation = CompositedObjectAnnotation(
            entity_id="rescue_boat_1",
            object_class="rescue_boat",
            background_id=bg_meta.background_id,
            bounding_box=BoundingBox(
                x=float(x0),
                y=float(y0),
                width=float(box_w),
                height=float(box_h),
            ),
            normalized_bounding_box=NormalizedBoundingBox(
                x=round(x0 / bg_w, 6),
                y=round(y0 / bg_h, 6),
                width=round(box_w / bg_w, 6),
                height=round(box_h / bg_h, 6),
            ),
            center=NormalizedPoint(
                x=round((x0 + box_w / 2.0) / bg_w, 6),
                y=round((y0 + box_h / 2.0) / bg_h, 6),
            ),
            visibility=visibility,
            occlusion=occlusion,
            visibility_ratio=visibility_ratio,
            original_pixel_count=original_pixel_count,
            visible_pixel_count=visible_pixel_count,
            submerged_pixel_count=submerged_pixel_count,
            placement=spec,
        )

        return CompositingResult(
            image=canvas.convert("RGB"),
            background_id=bg_meta.background_id,
            background_image_path=str(bg_path),
            width=bg_w,
            height=bg_h,
            annotations=[annotation],
            original_mask=original_mask,
            visible_mask=visible_mask,
        )
