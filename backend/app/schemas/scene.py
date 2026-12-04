from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


Environment = Literal[
    "rural_village",
    "urban_settlement",
    "flooded_highway",
    "agricultural_region",
]

FloodSeverity = Literal["low", "moderate", "severe", "extreme"]

WeatherCondition = Literal["clear", "overcast", "heavy_rainfall", "fog"]

CameraPerspective = Literal["aerial_drone", "high_angle_drone", "oblique_aerial"]

Capability = Literal[
    "object_counting",
    "spatial_reasoning",
    "occlusion_visibility",
    "obstacle_identification",
    "cross_object_reasoning",
    "mixed",
]

Difficulty = Literal["easy", "medium", "hard", "expert"]


class SceneConfig(BaseModel):
    """Structured scene configuration submitted by the user or API caller."""

    environment: Environment = "rural_village"
    flood_severity: FloodSeverity = "moderate"
    weather: WeatherCondition = "overcast"
    camera_perspective: CameraPerspective = "aerial_drone"
    capability: Capability = "mixed"
    difficulty: Difficulty = "medium"
    additional_instructions: Optional[str] = None
    seed: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)

    # Optional explicit scene-element overrides (deterministic defaults used when omitted)
    num_people: Optional[int] = Field(default=None, ge=0, le=20)
    num_buildings: Optional[int] = Field(default=None, ge=0, le=16)
    num_boats: Optional[int] = Field(default=None, ge=0, le=10)
    num_trees: Optional[int] = Field(default=None, ge=0, le=30)
    num_debris: Optional[int] = Field(default=None, ge=0, le=20)
    num_roads: Optional[int] = Field(default=None, ge=0, le=6)
    water_coverage: Optional[float] = Field(default=None, ge=0.05, le=0.95)

    @field_validator("weather", mode="before")
    @classmethod
    def normalize_weather(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().lower() == "foggy":
            return "fog"
        return value
