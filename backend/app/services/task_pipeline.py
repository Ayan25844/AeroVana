from __future__ import annotations

import io
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from app.core.config import get_settings
from app.providers.image.agnes_image_provider import (
    AgnesEditRequest,
    AgnesImageProvider,
)
from app.renderers.base import SceneRenderer
from app.renderers.difficulty_transforms import apply_difficulty_transforms
from app.renderers.procedural_flood_renderer import ProceduralFloodRenderer
from app.repositories.task_repository import TaskRepository
from app.schemas.nlp_scene import NLPSceneSpecification
from app.schemas.scene import BenchmarkDivision, SceneConfig, default_transform_for_division
from app.schemas.task import SceneEntity, SceneImage, TaskLifecycleStage, VisualTask
from app.services.agnes_annotation_proposer import (
    AgnesAnnotationProposer,
    AgnesProposalError,
    AnnotationProposalResult,
)
from app.services.ground_truth import GroundTruthEngine
from app.services.question_generator import QuestionGenerator
from app.services.scene_planner import ScenePlanner
from app.services.task_validator import TaskValidator
from app.storage.image_storage import ImageStorage


logger = logging.getLogger(__name__)


def _build_agnes_prompt_from_nlp(
    spec: NLPSceneSpecification, division: BenchmarkDivision
) -> str:
    """Build one coherent multi-entity Agnes prompt directly from an NLPSceneSpecification."""
    entity_clauses: list[str] = []
    for ent in spec.entities:
        label = ent.subtype or ent.entity_class.replace("_", " ")
        occ_note = (
            f", partially occluded by {ent.occluded_by}"
            if ent.occluded_by
            else (f", occlusion={ent.occlusion}" if ent.occlusion != "none" else "")
        )
        sub_note = f", {ent.submersion}ly submerged" if ent.submersion not in ("none", "uncertain") else ""
        entity_clauses.append(
            f"{ent.quantity} {label} ({ent.situation}, located in {ent.location_in_scene}{occ_note}{sub_note})"
        )

    rel_clauses = [
        f"{rel.source_id} {rel.relation.replace('_', ' ')} {rel.target}"
        for rel in spec.spatial_relationships
    ]

    env = spec.environment
    env_parts: list[str] = []
    if env.setting != "unknown":
        env_parts.append(f"{env.setting} flood setting")
    if env.landscape_features:
        env_parts.append(", ".join(env.landscape_features))
    if env.floodwater_appearance and env.floodwater_appearance != "unspecified":
        env_parts.append(f"{env.floodwater_appearance} floodwater")
    if env.weather != "unknown":
        env_parts.append(f"{env.weather.replace('_', ' ')} weather")
    if env.vegetation_present:
        env_parts.append("surrounding vegetation")
    if env.debris_present:
        env_parts.append("floating flood debris")

    diff_guidance = {
        "normal": "Targets must be clearly identifiable and reasonably sized with good visibility and minimal unintended occlusion.",
        "moderate": "Targets should be moderately sized/distant with natural partial occlusion and mild atmospheric haze.",
        "difficult": "Targets should be small or distant with significant partial occlusion, reduced visibility, and challenging flood lighting.",
    }[division]

    entities_text = "; ".join(entity_clauses) if entity_clauses else "a realistic flood-rescue scene"
    rel_text = f" Spatial layout: {'; '.join(rel_clauses)}." if rel_clauses else ""
    env_text = f" Environment: {', '.join(env_parts)}." if env_parts else ""

    return (
        "Edit the supplied real aerial flood photograph to depict a coherent, documentary "
        f"aerial flood-rescue scene containing ONLY: {entities_text}.{rel_text}{env_text} "
        f"{diff_guidance} "
        "Maintain photorealistic proportions, natural materials, physically plausible lighting, "
        "shadows, water contact, and reflections. Do not add unrequested objects, text, labels, "
        "cartoon outlines, or flat illustrations."
    )


def _build_agnes_prompt_for_division(division: BenchmarkDivision) -> str:
    base_rules = (
        "Edit the supplied real aerial flood photograph to add exactly one photorealistic "
        "inflatable flood-rescue boat in the open floodwater. The boat must have realistic hull "
        "geometry, natural proportions, rubberized fabric seams, muted weathered orange and dark-grey "
        "colouring, realistic lighting, natural water contact, subtle wake, and physically plausible "
        "shadows and reflections. No cartoon outlines, no flat colours, no illustration. "
        "Preserve the surrounding flood landscape as closely as possible. Do not add text or labels."
    )
    if division == "normal":
        return (
            f"{base_rules} Place a reasonably large, clearly identifiable rescue boat in the "
            "foreground/mid-ground floodwater with good visibility and minimal occlusion."
        )
    if division == "moderate":
        return (
            f"{base_rules} Place a medium-to-small rescue boat at a moderate distance in the "
            "floodwater with partial waterline submersion and mild atmospheric haze."
        )
    return (
        f"{base_rules} Place a small, distant rescue boat in the floodwater with significant "
        "partial occlusion or reflections, reduced visibility, and challenging aerial lighting."
    )


class TaskPipeline:
    """Orchestrates on-demand generation of one complete synthetic visual task."""

    def __init__(
        self,
        planner: ScenePlanner | None = None,
        renderer: SceneRenderer | None = None,
        ground_truth: GroundTruthEngine | None = None,
        question_generator: QuestionGenerator | None = None,
        validator: TaskValidator | None = None,
        image_storage: ImageStorage | None = None,
        task_repo: TaskRepository | None = None,
        agnes_provider: AgnesImageProvider | None = None,
        annotation_proposer: AgnesAnnotationProposer | None = None,
    ):
        self.planner = planner or ScenePlanner()
        self.renderer = renderer or ProceduralFloodRenderer()
        self.ground_truth = ground_truth or GroundTruthEngine()
        self.question_generator = question_generator or QuestionGenerator()
        self.validator = validator or TaskValidator()
        self.image_storage = image_storage or ImageStorage()
        self.task_repo = task_repo or TaskRepository()
        self.agnes_provider = agnes_provider
        self.annotation_proposer = annotation_proposer

    def generate_task(self, config: SceneConfig) -> tuple[VisualTask, Path]:
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        # 1. Plan deterministic scene (auto-selects curated AIFloodSense background when enabled)
        planned = self.planner.plan(config)
        logger.info("Planned scene %s (seed=%s, objects=%d)", task_id, planned.seed, len(planned.objects))

        transform_cfg = config.transform_config or (
            default_transform_for_division(config.division) if config.division else None
        )

        # 2 & 3. Photorealistic Agnes generation for curated-background tasks; legacy procedural otherwise
        source_bg_meta: dict[str, object] | None = None
        gen_provider_name: str | None = None
        gen_status: str | None = None
        ann_status = "pending_verification"

        if planned.is_background_selection_only and planned.selected_background is not None:
            division: BenchmarkDivision = config.division or (
                config.nlp_spec.division if config.nlp_spec else "normal"
            )
            active_cfg = transform_cfg or default_transform_for_division(division)
            provider = self.agnes_provider or AgnesImageProvider()
            prompt = (
                _build_agnes_prompt_from_nlp(config.nlp_spec, division)
                if config.nlp_spec is not None
                else _build_agnes_prompt_for_division(division)
            )

            # Never fall back to geometric rendering if Agnes fails
            agnes_res = provider.edit_image(
                AgnesEditRequest(
                    prompt=prompt,
                    image_path=Path(planned.selected_background.image_path),
                    resolution="1K",
                    aspect_ratio="4:3",
                )
            )
            with Image.open(io.BytesIO(agnes_res.image_bytes)) as raw_gen:
                image = raw_gen.convert("RGB")

            if division in ("moderate", "difficult") or config.transform_config is not None:
                image = apply_difficulty_transforms(image, active_cfg, seed=planned.seed)

            # Resize back to planned dimensions if Agnes returned a slightly different 4:3 size
            if image.size != (planned.width, planned.height):
                image = image.resize((planned.width, planned.height), Image.Resampling.LANCZOS)

            # Never fabricate ground-truth annotations before independent verification
            entities: list[SceneEntity] = []
            questions = []
            gen_provider_name = agnes_res.model_id
            gen_status = "generated"
            source_bg_meta = {
                "background_id": planned.selected_background.background_id,
                "source_dataset": planned.selected_background.source_dataset,
                "flood_pixel_ratio": planned.selected_background.flood_pixel_ratio,
                "environment_suggestion": planned.selected_background.environment_suggestion,
                "camera_view_suggestion": planned.selected_background.camera_view_suggestion,
                "licence_name": planned.selected_background.licence_name,
            }
            description = (
                f"Photorealistic {division} flood-rescue derivative generated via {agnes_res.model_id} "
                f"from curated background '{planned.selected_background.background_id}'. "
                "Awaiting independent ground-truth annotation verification."
            )
        else:
            image = self.renderer.render(planned)
            if transform_cfg is not None:
                image = apply_difficulty_transforms(image, transform_cfg, seed=planned.seed)
            entities = self.ground_truth.build_entities(planned)
            questions = self.question_generator.generate(
                entities=entities,
                requested_capability=config.capability,
                max_questions=5,
            )
            description = planned.description

        stored_image = self.image_storage.save_image(task_id, image)
        image_path = stored_image.local_path
        image_url = stored_image.public_url

        ai_proposals: AnnotationProposalResult | None = None
        if planned.is_background_selection_only:
            proposer = self.annotation_proposer
            if proposer is None and (get_settings().agnes_api_key or "").strip():
                proposer = AgnesAnnotationProposer()
            if proposer is not None:
                context_text = (
                    config.nlp_spec.raw_description
                    if config.nlp_spec is not None
                    else config.additional_instructions
                )
                try:
                    ai_proposals = proposer.propose(image_path, context=context_text)
                except (AgnesProposalError, OSError, ValueError) as exc:
                    logger.warning("Non-fatal AI annotation proposal failure for %s: %s", task_id, exc)

        task = VisualTask(
            id=task_id,
            status="completed",
            generation_stage="validating_evidence",
            error=None,
            created_at=created_at,
            description=description,
            config=planned.config,
            image=SceneImage(url=image_url, width=image.width, height=image.height),
            entities=entities,
            questions=questions,
            validation=None,
            division=config.division,
            source_background_id=(
                planned.selected_background.background_id
                if planned.selected_background is not None
                else None
            ),
            source_background_metadata=source_bg_meta,
            image_generation_provider=gen_provider_name,
            image_generation_status=gen_status,
            annotation_verification_status=ann_status,
            lifecycle_stage=(
                "annotation_pending"
                if planned.is_background_selection_only
                else "benchmark_ready"
            ),
            nlp_spec=config.nlp_spec,
            transform_config=transform_cfg,
            ground_truth_verified=False if planned.is_background_selection_only else True,
            ai_proposals=ai_proposals,
        )

        # 6. Independent automated validation
        task.validation = self.validator.validate(task, image_path=image_path)

        # 7. Persist to PostgreSQL (store durable Supabase object path, not local cache path)
        self.task_repo.save(task, image_path=stored_image.object_path)
        logger.info("Generated and persisted task %s (validation=%s)", task_id, task.validation.status)
        return task, image_path
