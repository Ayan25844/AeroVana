from __future__ import annotations

import math
import random
from typing import Optional

from app.core.config import get_settings
from app.datasets.background_selector import BackgroundSelector
from app.renderers.base import PlannedObject, PlannedScene
from app.schemas.scene import SceneConfig


WATER_COVERAGE_BY_SEVERITY = {
    "low": (0.22, 0.35),
    "moderate": (0.40, 0.58),
    "severe": (0.60, 0.78),
    "extreme": (0.78, 0.92),
}

DEFAULT_COUNTS_BY_ENV = {
    "rural_village": {"buildings": (3, 5), "roads": (1, 2), "trees": (5, 9), "boats": (1, 2), "people": (2, 4), "debris": (2, 4)},
    "urban_settlement": {"buildings": (4, 7), "roads": (2, 3), "trees": (2, 5), "boats": (1, 3), "people": (2, 5), "debris": (2, 5)},
    "flooded_highway": {"buildings": (1, 3), "roads": (2, 3), "trees": (3, 6), "boats": (1, 2), "people": (2, 4), "debris": (3, 5)},
    "agricultural_region": {"buildings": (1, 3), "roads": (1, 2), "trees": (4, 8), "boats": (1, 2), "people": (1, 3), "debris": (1, 3)},
}


def _boxes_overlap(
    ax: int, ay: int, aw: int, ah: int,
    bx: int, by: int, bw: int, bh: int,
    pad: int = 8,
) -> bool:
    return not (
        ax + aw + pad <= bx
        or bx + bw + pad <= ax
        or ay + ah + pad <= by
        or by + bh + pad <= ay
    )


def _clamp_box(x: int, y: int, w: int, h: int, img_w: int, img_h: int) -> tuple[int, int, int, int]:
    w = max(8, min(w, img_w - 4))
    h = max(8, min(h, img_h - 4))
    x = max(2, min(x, img_w - w - 2))
    y = max(2, min(y, img_h - h - 2))
    return x, y, w, h


class ScenePlanner:
    """Deterministically converts a SceneConfig into a spatially consistent PlannedScene."""

    def __init__(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
        background_selector: Optional[BackgroundSelector] = None,
    ):
        settings = get_settings()
        self.width = width or settings.image_width
        self.height = height or settings.image_height
        self.background_selector = background_selector

    def plan(self, config: SceneConfig) -> PlannedScene:
        seed = config.seed if config.seed is not None else random.randint(1, 999_999_999)
        rng = random.Random(seed)
        resolved_config = config.model_copy(update={"seed": seed})

        if config.use_real_background or config.background_id is not None:
            selector = self.background_selector or BackgroundSelector()
            selected = selector.select(resolved_config, rng)
            description = (
                f"Selected real flood background '{selected.background_id}' "
                f"({selected.source_dataset}, {selected.width}x{selected.height}, "
                f"selection-only; no synthetic objects placed)."
            )
            return PlannedScene(
                seed=seed,
                width=selected.width,
                height=selected.height,
                config=resolved_config,
                water_coverage=selected.flood_pixel_ratio or 0.0,
                water_polygons=[],
                objects=[],
                description=description,
                selected_background=selected,
            )

        # Water coverage
        if config.water_coverage is not None:
            water_cov = config.water_coverage
        else:
            lo, hi = WATER_COVERAGE_BY_SEVERITY[config.flood_severity]
            water_cov = round(rng.uniform(lo, hi), 2)

        # Generate organic floodwater polygon(s)
        water_polygons = self._plan_water_polygons(rng, water_cov, config.environment)

        env_defaults = DEFAULT_COUNTS_BY_ENV[config.environment]
        n_roads = config.num_roads if config.num_roads is not None else rng.randint(*env_defaults["roads"])
        n_buildings = config.num_buildings if config.num_buildings is not None else rng.randint(*env_defaults["buildings"])
        n_boats = config.num_boats if config.num_boats is not None else rng.randint(*env_defaults["boats"])
        n_people = config.num_people if config.num_people is not None else rng.randint(*env_defaults["people"])
        n_trees = config.num_trees if config.num_trees is not None else rng.randint(*env_defaults["trees"])
        n_debris = config.num_debris if config.num_debris is not None else rng.randint(*env_defaults["debris"])

        # Difficulty adjustments
        if config.difficulty in ("hard", "expert") and config.num_people is None:
            n_people = max(n_people, 3)
        if config.difficulty == "easy" and config.num_debris is None:
            n_debris = min(n_debris, 2)

        objects: list[PlannedObject] = []
        occupied_land: list[tuple[int, int, int, int]] = []

        # 1. Roads
        road_objects: list[PlannedObject] = []
        for idx in range(n_roads):
            is_horizontal = (idx % 2 == 0) if config.environment != "flooded_highway" else True
            if is_horizontal:
                rw = rng.randint(int(self.width * 0.55), self.width - 40)
                rh = rng.randint(46, 68)
                rx = rng.randint(20, max(20, self.width - rw - 20))
                ry = rng.randint(80 + idx * 140, min(self.height - rh - 60, 220 + idx * 200))
            else:
                rw = rng.randint(46, 64)
                rh = rng.randint(int(self.height * 0.5), self.height - 60)
                rx = rng.randint(100 + idx * 220, min(self.width - rw - 80, 320 + idx * 260))
                ry = rng.randint(20, max(20, self.height - rh - 20))
            rx, ry, rw, rh = _clamp_box(rx, ry, rw, rh, self.width, self.height)
            road = PlannedObject(
                entity_id=f"road_{idx + 1}",
                object_class="road_segment",
                x=rx,
                y=ry,
                width=rw,
                height=rh,
                visibility="visible",
                occlusion="none",
                z_index=1,
                attributes={"orientation": "horizontal" if is_horizontal else "vertical", "blocked": False},
            )
            road_objects.append(road)
            objects.append(road)

        # 2. Buildings (avoid overlapping roads & other buildings)
        building_objects: list[PlannedObject] = []
        for idx in range(n_buildings):
            bw = rng.randint(88, 138)
            bh = rng.randint(68, 108)
            placed = False
            for _ in range(60):
                bx = rng.randint(30, self.width - bw - 30)
                by = rng.randint(30, self.height - bh - 30)
                if any(_boxes_overlap(bx, by, bw, bh, r.x, r.y, r.width, r.height, pad=14) for r in road_objects):
                    continue
                if any(_boxes_overlap(bx, by, bw, bh, ox, oy, ow, oh, pad=24) for ox, oy, ow, oh in occupied_land):
                    continue
                placed = True
                break
            if not placed:
                continue
            bx, by, bw, bh = _clamp_box(bx, by, bw, bh, self.width, self.height)
            roof_style = rng.choice(["gable", "flat", "hip"])
            roof_color = rng.choice(["terracotta", "slate", "corrugated_metal", "concrete"])
            bldg = PlannedObject(
                entity_id=f"building_{len(building_objects) + 1}",
                object_class="building",
                x=bx,
                y=by,
                width=bw,
                height=bh,
                visibility="visible",
                occlusion="none",
                z_index=3,
                attributes={"roof_style": roof_style, "roof_color": roof_color},
            )
            building_objects.append(bldg)
            occupied_land.append((bx, by, bw, bh))
            objects.append(bldg)

        # 3. Rescue Boats
        boat_objects: list[PlannedObject] = []
        for idx in range(n_boats):
            bw = rng.randint(56, 76)
            bh = rng.randint(28, 38)
            placed = False
            for _ in range(60):
                bx = rng.randint(40, self.width - bw - 40)
                by = rng.randint(40, self.height - bh - 40)
                if any(_boxes_overlap(bx, by, bw, bh, ox, oy, ow, oh, pad=18) for ox, oy, ow, oh in occupied_land):
                    continue
                placed = True
                break
            if not placed:
                continue
            bx, by, bw, bh = _clamp_box(bx, by, bw, bh, self.width, self.height)
            boat = PlannedObject(
                entity_id=f"boat_{len(boat_objects) + 1}",
                object_class="rescue_boat",
                x=bx,
                y=by,
                width=bw,
                height=bh,
                visibility="visible",
                occlusion="none",
                z_index=4,
                attributes={"color": rng.choice(["orange", "yellow"]), "heading": rng.choice(["east", "west"])},
            )
            boat_objects.append(boat)
            occupied_land.append((bx, by, bw, bh))
            objects.append(boat)

        # 4. Debris (some deliberately block roads for obstacle_identification!)
        debris_objects: list[PlannedObject] = []
        for idx in range(n_debris):
            dw = rng.randint(36, 58)
            dh = rng.randint(24, 42)
            blocked_road: Optional[PlannedObject] = None
            if idx == 0 and road_objects and rng.random() < 0.8:
                # Place directly across first road segment
                road = road_objects[0]
                if road.attributes.get("orientation") == "horizontal":
                    dw = rng.randint(34, 48)
                    dh = max(road.height + 6, 44)
                    dx = road.x + int(road.width * rng.uniform(0.3, 0.65)) - dw // 2
                    dy = road.y - 3
                else:
                    dw = max(road.width + 6, 44)
                    dh = rng.randint(34, 48)
                    dx = road.x - 3
                    dy = road.y + int(road.height * rng.uniform(0.3, 0.65)) - dh // 2
                blocked_road = road
            else:
                placed = False
                for _ in range(40):
                    dx = rng.randint(30, self.width - dw - 30)
                    dy = rng.randint(30, self.height - dh - 30)
                    if any(_boxes_overlap(dx, dy, dw, dh, ox, oy, ow, oh, pad=12) for ox, oy, ow, oh in occupied_land):
                        continue
                    placed = True
                    break
                if not placed:
                    continue

            dx, dy, dw, dh = _clamp_box(dx, dy, dw, dh, self.width, self.height)
            debris_kind = rng.choice(["fallen_tree", "wreckage", "flood_debris"])
            rels: list[dict[str, str]] = []
            if blocked_road is not None:
                rels.append({"type": "blocks_road", "target_id": blocked_road.entity_id})
                blocked_road.attributes["blocked"] = True
                blocked_road.relationships.append({"type": "blocked_by", "target_id": f"debris_{len(debris_objects) + 1}"})
            debris = PlannedObject(
                entity_id=f"debris_{len(debris_objects) + 1}",
                object_class="debris",
                x=dx,
                y=dy,
                width=dw,
                height=dh,
                visibility="visible",
                occlusion="none",
                z_index=4,
                attributes={"kind": debris_kind},
                relationships=rels,
            )
            debris_objects.append(debris)
            occupied_land.append((dx, dy, dw, dh))
            objects.append(debris)

        # 5. People (rooftop, near building left/right, near boat, or partially obscured)
        person_objects: list[PlannedObject] = []
        pw, ph = 22, 26
        for idx in range(n_people):
            rels = []
            visibility = "visible"
            occlusion = "none"
            placement_mode = "open"

            if idx == 0 and building_objects:
                # Place person on rooftop or beside building
                bldg = building_objects[0]
                if rng.random() < 0.5:
                    px = int(bldg.x + bldg.width * 0.5 - pw / 2)
                    py = int(bldg.y + bldg.height * 0.45 - ph / 2)
                    rels.append({"type": "on_rooftop", "target_id": bldg.entity_id})
                    placement_mode = "rooftop"
                else:
                    side = rng.choice(["left", "right"])
                    px = (bldg.x - pw - 16) if side == "left" else (bldg.x + bldg.width + 16)
                    py = int(bldg.center_y - ph / 2)
                    rels.append({"type": f"{side}_of", "target_id": bldg.entity_id})
                    placement_mode = f"{side}_of_building"
            elif idx == 1 and boat_objects:
                boat = boat_objects[0]
                px = boat.x + boat.width + 14
                if px + pw > self.width - 10:
                    px = boat.x - pw - 14
                py = int(boat.center_y - ph / 2)
                rels.append({"type": "near_boat", "target_id": boat.entity_id})
                placement_mode = "near_boat"
            else:
                placed = False
                for _ in range(50):
                    px = rng.randint(35, self.width - pw - 35)
                    py = rng.randint(35, self.height - ph - 35)
                    if any(_boxes_overlap(px, py, pw, ph, ox, oy, ow, oh, pad=10) for ox, oy, ow, oh in occupied_land):
                        continue
                    placed = True
                    break
                if not placed:
                    continue

            px, py, pw_c, ph_c = _clamp_box(px, py, pw, ph, self.width, self.height)
            person = PlannedObject(
                entity_id=f"person_{len(person_objects) + 1}",
                object_class="person",
                x=px,
                y=py,
                width=pw_c,
                height=ph_c,
                visibility=visibility,
                occlusion=occlusion,
                z_index=5,
                attributes={
                    "vest_color": rng.choice(["bright_orange", "yellow", "red"]),
                    "placement": placement_mode,
                },
                relationships=rels,
            )
            person_objects.append(person)
            occupied_land.append((px, py, pw_c, ph_c))
            objects.append(person)

        # 6. Trees (can partially obscure a person if occlusion_visibility or mixed is targeted)
        tree_objects: list[PlannedObject] = []
        obscure_target: Optional[PlannedObject] = None
        if person_objects and config.capability in ("occlusion_visibility", "mixed"):
            # Pick last person (not on rooftop) to partially obscure with a tree
            candidates = [p for p in person_objects if p.attributes.get("placement") != "rooftop"]
            if candidates:
                obscure_target = candidates[-1]

        for idx in range(n_trees):
            tw = rng.randint(44, 68)
            th = rng.randint(44, 68)
            if idx == 0 and obscure_target is not None:
                # Overlap ~35-45% of obscure_target's bounding box from upper-left or right
                tx = obscure_target.x - tw + 12
                ty = obscure_target.y - th + 14
                tx, ty, tw, th = _clamp_box(tx, ty, tw, th, self.width, self.height)
                obscure_target.occlusion = "partial"
                obscure_target.visibility = "partially_visible"
                obscure_target.relationships.append(
                    {"type": "partially_obscured_by", "target_id": f"tree_{len(tree_objects) + 1}"}
                )
            else:
                placed = False
                for _ in range(50):
                    tx = rng.randint(20, self.width - tw - 20)
                    ty = rng.randint(20, self.height - th - 20)
                    if any(_boxes_overlap(tx, ty, tw, th, ox, oy, ow, oh, pad=10) for ox, oy, ow, oh in occupied_land):
                        continue
                    placed = True
                    break
                if not placed:
                    continue
                tx, ty, tw, th = _clamp_box(tx, ty, tw, th, self.width, self.height)

            tree = PlannedObject(
                entity_id=f"tree_{len(tree_objects) + 1}",
                object_class="tree",
                x=tx,
                y=ty,
                width=tw,
                height=th,
                visibility="visible",
                occlusion="none",
                z_index=6,  # Trees render above ground people so partial occlusion is visually real
                attributes={"foliage": rng.choice(["dense", "sparse"])},
            )
            tree_objects.append(tree)
            occupied_land.append((tx, ty, tw, th))
            objects.append(tree)

        # Compute spatial relationships (left_of / right_of building, closest to boat)
        self._enrich_spatial_relationships(person_objects, building_objects, boat_objects)

        description = (
            f"Synthetic {config.camera_perspective.replace('_', ' ')} view of a "
            f"{config.flood_severity}-severity flooded {config.environment.replace('_', ' ')} "
            f"under {config.weather.replace('_', ' ')} conditions "
            f"({len(person_objects)} people, {len(building_objects)} buildings, "
            f"{len(boat_objects)} rescue boats, {len(debris_objects)} debris clusters)."
        )

        return PlannedScene(
            seed=seed,
            width=self.width,
            height=self.height,
            config=resolved_config,
            water_coverage=water_cov,
            water_polygons=water_polygons,
            objects=objects,
            description=description,
        )

    def _plan_water_polygons(
        self, rng: random.Random, water_coverage: float, environment: str
    ) -> list[list[tuple[int, int]]]:
        """Generate organic floodwater channel/basin polygons covering roughly water_coverage."""
        w, h = self.width, self.height
        # Create a wide meandering flood channel + secondary pool
        band_half = int((h * water_coverage) * 0.55)
        center_y = rng.randint(int(h * 0.35), int(h * 0.65))
        top_pts: list[tuple[int, int]] = []
        bot_pts: list[tuple[int, int]] = []
        steps = 10
        for i in range(steps + 1):
            px = int((w / steps) * i)
            wave = int(math.sin(i * 0.75 + rng.uniform(0, 1.5)) * 45)
            ty = max(0, center_y - band_half + wave + rng.randint(-22, 22))
            by = min(h, center_y + band_half + wave + rng.randint(-22, 22))
            top_pts.append((px, ty))
            bot_pts.append((px, by))
        main_poly = top_pts + list(reversed(bot_pts))
        return [main_poly]

    def _enrich_spatial_relationships(
        self,
        people: list[PlannedObject],
        buildings: list[PlannedObject],
        boats: list[PlannedObject],
    ) -> None:
        for person in people:
            existing_types = {r["type"] for r in person.relationships}
            if buildings and "on_rooftop" not in existing_types:
                nearest_b = min(
                    buildings,
                    key=lambda b: math.hypot(person.center_x - b.center_x, person.center_y - b.center_y),
                )
                side = "left_of" if person.center_x < nearest_b.center_x else "right_of"
                if side not in existing_types:
                    person.relationships.append({"type": side, "target_id": nearest_b.entity_id})
            if boats:
                nearest_boat = min(
                    boats,
                    key=lambda bt: math.hypot(person.center_x - bt.center_x, person.center_y - bt.center_y),
                )
                dist = math.hypot(person.center_x - nearest_boat.center_x, person.center_y - nearest_boat.center_y)
                person.attributes["nearest_boat_id"] = nearest_boat.entity_id
                person.attributes["nearest_boat_distance_px"] = round(dist, 1)
