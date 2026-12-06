from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Optional, Protocol

from PIL import Image

from app.schemas.scene import SceneConfig

if TYPE_CHECKING:
    from app.datasets.background_selector import SelectedBackground


@dataclass
class PlannedObject:
    """Explicit pre-render specification of a single scene object."""

    entity_id: str
    object_class: str  # building, road_segment, tree, rescue_boat, person, debris
    x: int
    y: int
    width: int
    height: int
    visibility: Literal["visible", "partially_visible", "submerged"] = "visible"
    occlusion: Literal["none", "partial", "heavy"] = "none"
    z_index: int = 1
    attributes: dict[str, Any] = field(default_factory=dict)
    relationships: list[dict[str, str]] = field(default_factory=list)

    @property
    def center_x(self) -> float:
        return self.x + self.width / 2.0

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2.0


@dataclass
class PlannedScene:
    """Complete deterministic scene blueprint before rendering."""

    seed: int
    width: int
    height: int
    config: SceneConfig
    water_coverage: float
    water_polygons: list[list[tuple[int, int]]]
    objects: list[PlannedObject]
    description: str
    selected_background: Optional[SelectedBackground] = None

    @property
    def is_background_selection_only(self) -> bool:
        return self.selected_background is not None and len(self.objects) == 0


class SceneRenderer(Protocol):
    """Provider interface for synthetic flood-scene renderers (procedural or diffusion)."""

    name: str
    model_name: str | None

    def render(self, scene: PlannedScene) -> Image.Image:
        """Render a PlannedScene into a PIL RGB Image matching scene.width x scene.height."""
        ...
