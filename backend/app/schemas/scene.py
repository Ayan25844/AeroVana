from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.nlp_scene import NLPSceneSpecification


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

BenchmarkDivision = Literal["normal", "moderate", "difficult"]


class DifficultyTransformConfig(BaseModel):
    """Deterministic image-difficulty transformations for three-division benchmarking."""

    division: BenchmarkDivision = "normal"
    target_scale: Optional[float] = Field(default=None, gt=0.01, le=0.80)
    submersion_ratio: Optional[float] = Field(default=None, ge=0.0, le=0.95)
    blur_radius: float = Field(default=0.0, ge=0.0, le=10.0)
    downsample_factor: float = Field(default=1.0, ge=0.20, le=1.0)
    haze_strength: float = Field(default=0.0, ge=0.0, le=0.85)
    brightness_factor: float = Field(default=1.0, ge=0.3, le=1.8)
    contrast_factor: float = Field(default=1.0, ge=0.3, le=1.8)
    noise_sigma: float = Field(default=0.0, ge=0.0, le=40.0)
    center_x: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    center_y: Optional[float] = Field(default=None, ge=0.05, le=0.95)
    rotation_deg: Optional[float] = Field(default=None, ge=-360.0, le=360.0)


DIVISION_TRANSFORM_PRESETS: dict[BenchmarkDivision, dict[str, float]] = {
    "normal": {
        "target_scale": 0.11,
        "submersion_ratio": 0.05,
        "blur_radius": 0.0,
        "downsample_factor": 1.0,
        "haze_strength": 0.0,
        "brightness_factor": 1.0,
        "contrast_factor": 1.0,
        "noise_sigma": 0.0,
    },
    "moderate": {
        "target_scale": 0.075,
        "submersion_ratio": 0.22,
        "blur_radius": 0.9,
        "downsample_factor": 0.75,
        "haze_strength": 0.18,
        "brightness_factor": 0.94,
        "contrast_factor": 0.88,
        "noise_sigma": 4.0,
    },
    "difficult": {
        "target_scale": 0.048,
        "submersion_ratio": 0.42,
        "blur_radius": 1.8,
        "downsample_factor": 0.50,
        "haze_strength": 0.34,
        "brightness_factor": 0.86,
        "contrast_factor": 0.76,
        "noise_sigma": 9.0,
    },
}


def default_transform_for_division(division: BenchmarkDivision) -> DifficultyTransformConfig:
    """Return deterministic default transformation settings for a benchmark division."""
    preset = DIVISION_TRANSFORM_PRESETS[division]
    return DifficultyTransformConfig(division=division, **preset)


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

    # Optional real-background selection (selection-only; disabled by default)
    use_real_background: bool = False
    background_id: Optional[str] = None
    background_min_flood_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    background_max_flood_ratio: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    # Three-division benchmarking (optional; preserves existing procedural defaults when omitted)
    division: Optional[BenchmarkDivision] = None
    transform_config: Optional[DifficultyTransformConfig] = None
    nlp_spec: Optional[NLPSceneSpecification] = None

    @model_validator(mode="after")
    def sync_difficulty_with_division(self) -> "SceneConfig":
        if self.division == "normal":
            self.difficulty = "easy"
        elif self.division == "moderate":
            self.difficulty = "medium"
        elif self.division == "difficult":
            self.difficulty = "hard"
        return self

    @field_validator("weather", mode="before")
    @classmethod
    def normalize_weather(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().lower() == "foggy":
            return "fog"
        return value
