from __future__ import annotations

import math
import random
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from app.renderers.base import PlannedObject, PlannedScene


ENV_PALETTES = {
    "rural_village": {
        "ground": (92, 108, 72),
        "ground_alt": (110, 98, 74),
        "water": (56, 86, 88),
        "water_shallow": (84, 108, 98),
        "road": (95, 92, 86),
    },
    "urban_settlement": {
        "ground": (108, 110, 106),
        "ground_alt": (88, 92, 90),
        "water": (52, 78, 86),
        "water_shallow": (76, 98, 102),
        "road": (72, 75, 80),
    },
    "flooded_highway": {
        "ground": (84, 102, 68),
        "ground_alt": (104, 100, 82),
        "water": (50, 82, 92),
        "water_shallow": (78, 106, 110),
        "road": (68, 72, 78),
    },
    "agricultural_region": {
        "ground": (98, 114, 62),
        "ground_alt": (118, 106, 68),
        "water": (64, 88, 78),
        "water_shallow": (92, 110, 90),
        "road": (112, 98, 78),
    },
}

ROOF_COLORS = {
    "terracotta": ((168, 88, 62), (138, 68, 46)),
    "slate": ((78, 88, 102), (58, 66, 78)),
    "corrugated_metal": ((136, 146, 152), (106, 116, 122)),
    "concrete": ((156, 152, 144), (126, 122, 114)),
}

VEST_COLORS = {
    "bright_orange": (245, 112, 32),
    "yellow": (240, 206, 44),
    "red": (214, 52, 48),
}


class ProceduralFloodRenderer:
    """Deterministic Pillow-based aerial flood-rescue scene renderer."""

    name = "procedural_pillow"
    model_name = "procedural-flood-v1"

    def render(self, scene: PlannedScene) -> Image.Image:
        rng = random.Random(scene.seed + 101)
        palette = ENV_PALETTES[scene.config.environment]

        img = Image.new("RGBA", (scene.width, scene.height), (*palette["ground"], 255))
        draw = ImageDraw.Draw(img, "RGBA")

        # 1. Terrain patches / agricultural furrows / urban blocks
        self._draw_terrain(draw, rng, scene, palette)

        # 2. Floodwater polygons + shoreline + ripples
        self._draw_floodwater(draw, rng, scene, palette)

        # 3. Render planned objects sorted by z_index
        perspective = scene.config.camera_perspective
        extrude = 0 if perspective == "aerial_drone" else (7 if perspective == "high_angle_drone" else 14)

        for obj in sorted(scene.objects, key=lambda o: o.z_index):
            if obj.object_class == "road_segment":
                self._draw_road(draw, rng, obj, palette)
            elif obj.object_class == "building":
                self._draw_building(draw, obj, extrude)
            elif obj.object_class == "rescue_boat":
                self._draw_boat(draw, obj)
            elif obj.object_class == "debris":
                self._draw_debris(draw, rng, obj)
            elif obj.object_class == "person":
                self._draw_person(draw, obj)
            elif obj.object_class == "tree":
                self._draw_tree(draw, rng, obj, extrude)

        # 4. Weather effects (lighting, rain streaks, fog haze)
        img = self._apply_weather(img, rng, scene)

        return img.convert("RGB")

    def _draw_terrain(
        self, draw: ImageDraw.ImageDraw, rng: random.Random, scene: PlannedScene, palette: dict
    ) -> None:
        w, h = scene.width, scene.height
        if scene.config.environment == "agricultural_region":
            # Subtle crop field patches
            for _ in range(18):
                x0 = rng.randint(0, w - 120)
                y0 = rng.randint(0, h - 90)
                pw = rng.randint(80, 200)
                ph = rng.randint(60, 140)
                col = palette["ground_alt"] if rng.random() < 0.5 else (86, 104, 56)
                draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(*col, 150))
                for fy in range(y0 + 6, y0 + ph, 10):
                    draw.line([(x0 + 4, fy), (x0 + pw - 4, fy)], fill=(70, 86, 48, 80), width=1)
        elif scene.config.environment == "urban_settlement":
            # Concrete lots and courtyards
            for _ in range(22):
                x0 = rng.randint(0, w - 100)
                y0 = rng.randint(0, h - 80)
                pw = rng.randint(70, 170)
                ph = rng.randint(50, 130)
                draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(*palette["ground_alt"], 130))
        else:
            # Organic terrain variation
            for _ in range(45):
                cx = rng.randint(0, w)
                cy = rng.randint(0, h)
                rx = rng.randint(35, 110)
                ry = rng.randint(25, 85)
                draw.ellipse(
                    [cx - rx, cy - ry, cx + rx, cy + ry],
                    fill=(*palette["ground_alt"], rng.randint(45, 105)),
                )

    def _draw_floodwater(
        self, draw: ImageDraw.ImageDraw, rng: random.Random, scene: PlannedScene, palette: dict
    ) -> None:
        for poly in scene.water_polygons:
            if len(poly) < 3:
                continue
            # Shallow murky border
            draw.polygon(poly, fill=(*palette["water_shallow"], 225))
            # Slightly inset deeper water
            cx = sum(p[0] for p in poly) / len(poly)
            cy = sum(p[1] for p in poly) / len(poly)
            inner = [(int(cx + (px - cx) * 0.92), int(cy + (py - cy) * 0.86)) for px, py in poly]
            draw.polygon(inner, fill=(*palette["water"], 235))

        # Water surface ripples
        for _ in range(90):
            rx = rng.randint(20, scene.width - 60)
            ry = rng.randint(20, scene.height - 20)
            rw = rng.randint(18, 52)
            draw.arc([rx, ry, rx + rw, ry + 8], start=10, end=170, fill=(148, 178, 182, 65), width=1)

    def _draw_road(
        self, draw: ImageDraw.ImageDraw, rng: random.Random, obj: PlannedObject, palette: dict
    ) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        # Shoulder
        draw.rectangle([x, y, x + w, y + h], fill=(122, 118, 108, 235))
        # Asphalt
        pad = 4
        draw.rectangle([x + pad, y + pad, x + w - pad, y + h - pad], fill=(*palette["road"], 245))
        # Dashed centerline
        if obj.attributes.get("orientation") == "horizontal":
            cy = y + h // 2
            for dx in range(x + 12, x + w - 18, 28):
                draw.line([(dx, cy), (min(dx + 14, x + w - 8), cy)], fill=(224, 206, 120, 210), width=2)
        else:
            cx = x + w // 2
            for dy in range(y + 12, y + h - 18, 28):
                draw.line([(cx, dy), (cx, min(dy + 14, y + h - 8))], fill=(224, 206, 120, 210), width=2)
        # Water puddle patches on road
        for _ in range(3):
            px = rng.randint(x + 6, max(x + 8, x + w - 34))
            py = rng.randint(y + 6, max(y + 8, y + h - 22))
            draw.ellipse([px, py, px + 26, py + 14], fill=(*palette["water"], 145))

    def _draw_building(self, draw: ImageDraw.ImageDraw, obj: PlannedObject, extrude: int) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        roof_color_key = str(obj.attributes.get("roof_color", "terracotta"))
        light_col, dark_col = ROOF_COLORS.get(roof_color_key, ROOF_COLORS["terracotta"])
        style = str(obj.attributes.get("roof_style", "gable"))

        # Ground/water drop shadow
        sh = 8 + extrude // 2
        draw.rectangle([x + sh, y + sh, x + w + sh, y + h + sh], fill=(20, 28, 30, 110))

        # Visible wall side for oblique / high-angle perspectives
        if extrude > 0:
            wall_h = min(extrude, max(6, h // 4))
            draw.rectangle([x, y + h - wall_h, x + w, y + h], fill=(182, 176, 166, 255))
            roof_y2 = y + h - wall_h
        else:
            roof_y2 = y + h

        # Roof base
        draw.rectangle([x, y, x + w, roof_y2], fill=(*light_col, 255), outline=(45, 48, 52, 220), width=2)

        if style == "gable":
            mid_y = (y + roof_y2) // 2
            draw.polygon([(x, mid_y), (x + w, mid_y), (x + w, roof_y2), (x, roof_y2)], fill=(*dark_col, 255))
            draw.line([(x + 2, mid_y), (x + w - 2, mid_y)], fill=(230, 225, 215, 190), width=2)
        elif style == "hip":
            inset = min(w, roof_y2 - y) // 4
            draw.polygon(
                [(x, y), (x + w, y), (x + w - inset, y + inset), (x + inset, y + inset)],
                fill=(*light_col, 255),
            )
            draw.polygon(
                [(x + inset, roof_y2 - inset), (x + w - inset, roof_y2 - inset), (x + w, roof_y2), (x, roof_y2)],
                fill=(*dark_col, 255),
            )
            draw.line([(x + inset, (y + roof_y2) // 2), (x + w - inset, (y + roof_y2) // 2)], fill=(220, 215, 205, 180), width=2)
        else:
            # Flat roof with parapet & rooftop unit
            pad = 6
            if w > 24 and (roof_y2 - y) > 24:
                draw.rectangle([x + pad, y + pad, x + w - pad, roof_y2 - pad], fill=(*dark_col, 255))
                draw.rectangle([x + 12, y + 12, x + 24, y + 22], fill=(195, 198, 202, 255))

    def _draw_boat(self, draw: ImageDraw.ImageDraw, obj: PlannedObject) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        hull_col = (238, 108, 32) if obj.attributes.get("color") == "orange" else (238, 198, 42)
        heading = obj.attributes.get("heading", "east")

        # Water wake ripples
        draw.arc([x - 14, y - 4, x + w + 14, y + h + 4], start=140, end=220, fill=(215, 232, 236, 150), width=2)

        # Hull polygon (pointed bow)
        if heading == "east":
            hull = [(x, y + 4), (x + int(w * 0.72), y), (x + w, y + h // 2), (x + int(w * 0.72), y + h), (x, y + h - 4)]
            motor_box = [x - 3, y + h // 2 - 4, x + 5, y + h // 2 + 4]
        else:
            hull = [(x + w, y + 4), (x + int(w * 0.28), y), (x, y + h // 2), (x + int(w * 0.28), y + h), (x + w, y + h - 4)]
            motor_box = [x + w - 5, y + h // 2 - 4, x + w + 3, y + h // 2 + 4]

        draw.polygon(hull, fill=(*hull_col, 255), outline=(42, 42, 46, 230))
        # Inner deck
        draw.ellipse([x + int(w * 0.18), y + 6, x + int(w * 0.78), y + h - 6], fill=(230, 228, 220, 235))
        # Bench seats
        draw.rectangle([x + int(w * 0.36), y + 7, x + int(w * 0.43), y + h - 7], fill=(112, 82, 56, 255))
        draw.rectangle([x + int(w * 0.56), y + 7, x + int(w * 0.63), y + h - 7], fill=(112, 82, 56, 255))
        # Outboard motor
        draw.rectangle(motor_box, fill=(45, 48, 52, 255))

    def _draw_debris(self, draw: ImageDraw.ImageDraw, rng: random.Random, obj: PlannedObject) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        kind = obj.attributes.get("kind", "flood_debris")
        # Shadow/silt base
        draw.ellipse([x, y + 2, x + w, y + h], fill=(54, 46, 36, 150))
        if kind == "fallen_tree":
            draw.line([(x + 3, y + h - 4), (x + w - 3, y + 4)], fill=(96, 68, 42, 255), width=6)
            for _ in range(4):
                bx = rng.randint(x + 6, x + w - 6)
                by = rng.randint(y + 6, y + h - 6)
                draw.ellipse([bx - 8, by - 7, bx + 8, by + 7], fill=(64, 96, 48, 235))
        else:
            for _ in range(6):
                px = rng.randint(x + 2, max(x + 4, x + w - 14))
                py = rng.randint(y + 2, max(y + 4, y + h - 10))
                col = rng.choice([(118, 86, 54), (92, 96, 98), (138, 114, 84)])
                draw.rectangle([px, py, px + rng.randint(10, 18), py + rng.randint(5, 10)], fill=(*col, 245))

    def _draw_person(self, draw: ImageDraw.ImageDraw, obj: PlannedObject) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        cx = x + w // 2
        cy = y + h // 2
        vest = VEST_COLORS.get(str(obj.attributes.get("vest_color", "bright_orange")), (245, 112, 32))

        # Drop shadow
        draw.ellipse([x + 3, y + 4, x + w, y + h], fill=(18, 22, 24, 115))
        # Legs
        draw.line([(cx - 3, cy + 2), (cx - 4, y + h - 2)], fill=(38, 46, 64, 255), width=3)
        draw.line([(cx + 3, cy + 2), (cx + 4, y + h - 2)], fill=(38, 46, 64, 255), width=3)
        # Torso / high-vis life vest
        draw.rounded_rectangle([cx - 6, cy - 5, cx + 6, cy + 5], radius=3, fill=(*vest, 255), outline=(40, 28, 20, 220))
        # Arms
        draw.line([(cx - 6, cy - 2), (x + 2, cy + 2)], fill=(*vest, 255), width=3)
        draw.line([(cx + 6, cy - 2), (x + w - 2, cy + 2)], fill=(*vest, 255), width=3)
        # Head
        draw.ellipse([cx - 4, y + 2, cx + 4, y + 10], fill=(228, 188, 152, 255), outline=(50, 38, 28, 220))

    def _draw_tree(
        self, draw: ImageDraw.ImageDraw, rng: random.Random, obj: PlannedObject, extrude: int
    ) -> None:
        x, y, w, h = obj.x, obj.y, obj.width, obj.height
        # Canopy shadow
        draw.ellipse([x + 6 + extrude // 2, y + 6 + extrude // 2, x + w + 6, y + h + 6], fill=(18, 28, 20, 95))
        # Outer dark foliage
        draw.ellipse([x, y, x + w, y + h], fill=(38, 78, 42, 245))
        # Inner lighter clusters
        for _ in range(4):
            ox = rng.randint(x + 4, max(x + 5, x + w // 2))
            oy = rng.randint(y + 4, max(y + 5, y + h // 2))
            cw = max(12, w // 2 - 4)
            ch = max(12, h // 2 - 4)
            draw.ellipse([ox, oy, ox + cw, oy + ch], fill=(64, 114, 58, 230))
        draw.ellipse([x + w // 4, y + h // 4, x + (3 * w) // 4, y + (3 * h) // 4], fill=(82, 134, 68, 200))

    def _apply_weather(self, img: Image.Image, rng: random.Random, scene: PlannedScene) -> Image.Image:
        weather = scene.config.weather
        if weather == "overcast":
            img = ImageEnhance.Brightness(img).enhance(0.92)
            img = ImageEnhance.Color(img).enhance(0.85)
        elif weather == "heavy_rainfall":
            img = ImageEnhance.Brightness(img).enhance(0.80)
            img = ImageEnhance.Color(img).enhance(0.75)
            overlay = Image.new("RGBA", img.size, (22, 32, 48, 35))
            rain_draw = ImageDraw.Draw(overlay, "RGBA")
            for _ in range(320):
                rx = rng.randint(0, scene.width)
                ry = rng.randint(0, scene.height)
                length = rng.randint(14, 28)
                rain_draw.line([(rx, ry), (rx - 5, ry + length)], fill=(205, 222, 238, 110), width=1)
            img = Image.alpha_composite(img, overlay)
        elif weather == "fog":
            img = img.filter(ImageFilter.GaussianBlur(radius=0.8))
            fog_layer = Image.new("RGBA", img.size, (215, 222, 226, 78))
            img = Image.alpha_composite(img, fog_layer)
        else:
            # Clear: slight crisp contrast boost
            img = ImageEnhance.Contrast(img).enhance(1.06)
        return img
