from __future__ import annotations

from app.renderers.base import PlannedScene
from app.schemas.task import (
    BoundingBox,
    EntityRelationship,
    NormalizedBoundingBox,
    NormalizedPoint,
    SceneEntity,
)


def _clamp01(val: float) -> float:
    return round(max(0.0, min(1.0, val)), 4)


class GroundTruthEngine:
    """Builds and preserves the independent scene graph from a PlannedScene."""

    def build_entities(self, scene: PlannedScene) -> list[SceneEntity]:
        entities: list[SceneEntity] = []
        w = float(scene.width)
        h = float(scene.height)

        for obj in scene.objects:
            bbox = BoundingBox(
                x=float(obj.x),
                y=float(obj.y),
                width=float(obj.width),
                height=float(obj.height),
            )
            norm_bbox = NormalizedBoundingBox(
                x=_clamp01(obj.x / w),
                y=_clamp01(obj.y / h),
                width=_clamp01(obj.width / w),
                height=_clamp01(obj.height / h),
            )
            center = NormalizedPoint(
                x=_clamp01(obj.center_x / w),
                y=_clamp01(obj.center_y / h),
            )
            relationships = [
                EntityRelationship(type=rel["type"], target_id=rel["target_id"])
                for rel in obj.relationships
            ]
            entities.append(
                SceneEntity(
                    id=obj.entity_id,
                    object_class=obj.object_class,
                    bounding_box=bbox,
                    normalized_bounding_box=norm_bbox,
                    center=center,
                    visibility=obj.visibility,
                    occlusion=obj.occlusion,
                    relationships=relationships,
                    attributes=dict(obj.attributes),
                )
            )
        return entities
