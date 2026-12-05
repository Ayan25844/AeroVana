from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.renderers.base import SceneRenderer
from app.renderers.procedural_flood_renderer import ProceduralFloodRenderer
from app.repositories.task_repository import TaskRepository
from app.schemas.scene import SceneConfig
from app.schemas.task import SceneImage, VisualTask
from app.services.ground_truth import GroundTruthEngine
from app.services.question_generator import QuestionGenerator
from app.services.scene_planner import ScenePlanner
from app.services.task_validator import TaskValidator
from app.storage.image_storage import ImageStorage


logger = logging.getLogger(__name__)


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
    ):
        self.planner = planner or ScenePlanner()
        self.renderer = renderer or ProceduralFloodRenderer()
        self.ground_truth = ground_truth or GroundTruthEngine()
        self.question_generator = question_generator or QuestionGenerator()
        self.validator = validator or TaskValidator()
        self.image_storage = image_storage or ImageStorage()
        self.task_repo = task_repo or TaskRepository()

    def generate_task(self, config: SceneConfig) -> tuple[VisualTask, Path]:
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        # 1. Plan deterministic scene
        planned = self.planner.plan(config)
        logger.info("Planned scene %s (seed=%s, objects=%d)", task_id, planned.seed, len(planned.objects))

        # 2. Render image from explicit specification and upload to Supabase Storage
        image = self.renderer.render(planned)
        stored_image = self.image_storage.save_image(task_id, image)
        image_path = stored_image.local_path
        image_url = stored_image.public_url

        # 3. Extract independent ground-truth scene graph
        entities = self.ground_truth.build_entities(planned)

        # 4 & 5. Generate questions & deterministic reference answers
        questions = self.question_generator.generate(
            entities=entities,
            requested_capability=config.capability,
            max_questions=5,
        )

        task = VisualTask(
            id=task_id,
            status="completed",
            generation_stage="validating_evidence",
            error=None,
            created_at=created_at,
            description=planned.description,
            config=planned.config,
            image=SceneImage(url=image_url, width=planned.width, height=planned.height),
            entities=entities,
            questions=questions,
            validation=None,
        )

        # 6. Independent automated validation
        task.validation = self.validator.validate(task, image_path=image_path)

        # 7. Persist to PostgreSQL (store durable Supabase object path, not local cache path)
        self.task_repo.save(task, image_path=stored_image.object_path)
        logger.info("Generated and persisted task %s (validation=%s)", task_id, task.validation.status)
        return task, image_path
