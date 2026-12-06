from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


NLPEntityClass = Literal["human", "animal", "rescue_vessel", "rescue_vehicle"]

NLPRelationType = Literal[
    "beside",
    "near",
    "behind",
    "on_top_of",
    "inside",
    "partially_hidden_by",
    "approaching",
    "moving_away_from",
]

NLPVisibility = Literal["visible", "partially_visible", "submerged", "uncertain"]
NLPOcclusion = Literal["none", "partial", "heavy", "uncertain"]
NLPSubmersion = Literal["none", "partial", "full", "uncertain"]


class NLPSceneEntity(BaseModel):
    """Structured entity extracted from a natural-language flood-rescue description."""

    instance_id: str = Field(min_length=1)
    entity_class: NLPEntityClass
    subtype: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=50)
    situation: str = Field(min_length=1)
    location_in_scene: str = "unspecified"
    visibility: NLPVisibility = "visible"
    occlusion: NLPOcclusion = "none"
    occluded_by: Optional[str] = None
    submersion: NLPSubmersion = "none"


class NLPSpatialRelationship(BaseModel):
    """Directed spatial or interaction relationship between entities or scene landmarks."""

    source_id: str
    relation: NLPRelationType
    target: str


class NLPEnvironmentSpec(BaseModel):
    """Environmental context extracted from natural language."""

    setting: Literal["rural", "urban", "mixed", "unknown"] = "unknown"
    landscape_features: list[str] = Field(default_factory=list)
    floodwater_appearance: str = "unspecified"
    weather: Literal["clear", "overcast", "heavy_rainfall", "fog", "unknown"] = "unknown"
    vegetation_present: Optional[bool] = None
    debris_present: Optional[bool] = None
    camera_perspective: Literal[
        "aerial_drone", "high_angle_drone", "oblique_aerial", "unknown"
    ] = "unknown"


class NLPSceneSpecification(BaseModel):
    """Validated structured scene specification produced by the NLP parser."""

    raw_description: str
    entities: list[NLPSceneEntity] = Field(default_factory=list)
    spatial_relationships: list[NLPSpatialRelationship] = Field(default_factory=list)
    environment: NLPEnvironmentSpec = Field(default_factory=NLPEnvironmentSpec)
    division: Literal["normal", "moderate", "difficult"] = "normal"
    conflicts: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    parser_provider: str = "google_gemini"
    parser_model: str = "gemini-3.5-flash-lite"


class NLPParseRequest(BaseModel):
    """Request body for parsing a natural-language flood-rescue description."""

    description: str = Field(min_length=5, max_length=2000)
    division: Optional[Literal["normal", "moderate", "difficult"]] = None
