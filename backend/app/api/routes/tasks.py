from __future__ import annotations

from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, status

from app.core.config import get_settings
from app.providers.image.agnes_image_provider import (
    AgnesConfigError,
    AgnesProviderError,
    AgnesTimeoutError,
)
from app.repositories.evaluation_repository import EvaluationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.evaluation import EvaluationResult
from app.schemas.nlp_scene import NLPParseRequest, NLPSceneSpecification
from app.schemas.scene import SceneConfig
from app.schemas.task import (
    HumanReviewRequest,
    NormalizedBoundingBox,
    NormalizedPoint,
    ProposeAnnotationsRequest,
    SaveDraftAnnotationsRequest,
    SceneEntity,
    TaskSummary,
    VerifiedObjectInput,
    VerifyTaskAnnotationsRequest,
    VisualTask,
)
from app.services.agnes_annotation_proposer import (
    DEFAULT_AGNES_VISION_MODEL,
    AgnesAnnotationProposer,
    AgnesProposalConfigError,
    AgnesProposalError,
    AgnesProposalResponseError,
)
from app.services.nlp_scene_parser import GeminiNLPSceneParser, NLPConfigError, NLPParserError
from app.services.question_generator import QuestionGenerator
from app.services.task_pipeline import TaskPipeline
from app.services.task_validator import TaskValidator


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/parse-nlp", response_model=NLPSceneSpecification)
def parse_nlp_scene(request: NLPParseRequest) -> NLPSceneSpecification:
    """Parse a natural-language flood-rescue description into a structured SceneSpecification."""
    parser = GeminiNLPSceneParser()
    try:
        return parser.parse(request.description, division_override=request.division)
    except NLPConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except NLPParserError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/generate", response_model=VisualTask, status_code=status.HTTP_201_CREATED)
def generate_task(config: SceneConfig) -> VisualTask:
    """Generate exactly one flood-rescue visual task on demand."""
    pipeline = TaskPipeline()
    try:
        task, _ = pipeline.generate_task(config)
    except AgnesConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AgnesTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except AgnesProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return task


@router.get("", response_model=list[TaskSummary])
def list_tasks(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    environment: Optional[str] = Query(default=None),
    capability: Optional[str] = Query(default=None),
    validation_status: Optional[str] = Query(default=None),
) -> list[TaskSummary]:
    repo = TaskRepository()
    return repo.list_summaries(
        limit=limit,
        offset=offset,
        environment=environment,
        capability=capability,
        validation_status=validation_status,
    )


@router.get("/{task_id}", response_model=VisualTask)
def get_task(task_id: str) -> VisualTask:
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return task


@router.get("/{task_id}/evaluations", response_model=list[EvaluationResult])
def list_task_evaluations(task_id: str) -> list[EvaluationResult]:
    """Return all evaluation runs scoped strictly to the specified task."""
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return EvaluationRepository().list_for_task(task_id)


@router.post("/{task_id}/validate", response_model=VisualTask)
def validate_task(task_id: str) -> VisualTask:
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")

    image_path = repo.get_image_path(task_id)
    prev_review = task.validation.human_review_status if task.validation else "unreviewed"
    prev_notes = task.validation.human_review_notes if task.validation else None

    validator = TaskValidator()
    task.validation = validator.validate(
        task,
        image_path=image_path,
        human_review_status=prev_review,
        human_review_notes=prev_notes,
    )
    repo.save(task)
    return task


@router.post("/{task_id}/human-review", response_model=VisualTask)
def submit_human_review(task_id: str, body: HumanReviewRequest) -> VisualTask:
    """Record human visual review status after inspecting the image and ground-truth overlays."""
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")

    image_path = repo.get_image_path(task_id)
    if task.validation is None:
        task.validation = TaskValidator().validate(
            task,
            image_path=image_path,
            human_review_status=body.status,
            human_review_notes=body.notes,
        )
    else:
        task.validation.human_review_status = body.status
        task.validation.human_review_notes = body.notes

    repo.save(task)
    return task


def _build_scene_entities(
    items: list[VerifiedObjectInput],
    width: float,
    height: float,
    *,
    verified: bool,
) -> list[SceneEntity]:
    entities: list[SceneEntity] = []
    used_ids: set[str] = set()
    class_counters: dict[str, int] = {}

    for item in items:
        candidate_id = (item.id or "").strip()
        if candidate_id and candidate_id not in used_ids:
            entity_id = candidate_id
        else:
            counter = class_counters.get(item.object_class, 0) + 1
            while f"{item.object_class}_{counter}" in used_ids:
                counter += 1
            class_counters[item.object_class] = counter
            entity_id = f"{item.object_class}_{counter}"
        used_ids.add(entity_id)

        bb = item.bounding_box
        nx = round(max(0.0, min(1.0, bb.x / width)), 6)
        ny = round(max(0.0, min(1.0, bb.y / height)), 6)
        nw = round(max(0.0, min(1.0 - nx, bb.width / width)), 6)
        nh = round(max(0.0, min(1.0 - ny, bb.height / height)), 6)
        cx = round(max(0.0, min(1.0, (bb.x + bb.width / 2.0) / width)), 6)
        cy = round(max(0.0, min(1.0, (bb.y + bb.height / 2.0) / height)), 6)
        entities.append(
            SceneEntity(
                id=entity_id,
                object_class=item.object_class,
                bounding_box=bb,
                normalized_bounding_box=NormalizedBoundingBox(
                    x=nx, y=ny, width=nw, height=nh
                ),
                center=NormalizedPoint(x=cx, y=cy),
                visibility=item.visibility,
                occlusion=item.occlusion,
                visibility_ratio=item.visibility_ratio,
                ground_truth_verified=verified,
                relationships=list(item.relationships),
                attributes={"situation": item.situation} if item.situation else {},
            )
        )
    return entities


@router.post("/{task_id}/annotations/propose", response_model=VisualTask)
def propose_task_annotations(
    task_id: str,
    request: Request,
    body: Optional[ProposeAnnotationsRequest] = None,
) -> VisualTask:
    """Generate unverified AI bounding-box proposals for a task's image."""
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    image_path = repo.get_image_path(task_id)
    if image_path is None or not image_path.is_file():
        raise HTTPException(status_code=400, detail="Task has no accessible image on disk.")

    model_id = (body.model_id if body and body.model_id else None) or DEFAULT_AGNES_VISION_MODEL
    context = body.context if body and body.context else task.description
    http_client = getattr(request.app.state, "annotation_proposal_client", None)
    if http_client is None:
        http_client = httpx.Client(timeout=get_settings().agnes_timeout_seconds)
        request.app.state.annotation_proposal_client = http_client
    proposer = AgnesAnnotationProposer(model_id=model_id, http_client=http_client)
    try:
        proposal = proposer.propose(image_path, context=context)
    except AgnesProposalConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (AgnesProposalResponseError, AgnesProposalError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    task.ai_proposals = proposal
    if not task.ground_truth_verified:
        task.draft_annotations = []
        task.entities = []
        task.questions = []
        task.annotation_verification_status = "pending_verification"
        task.lifecycle_stage = "annotation_pending"
    repo.save(task)
    return task


@router.put("/{task_id}/annotations/draft", response_model=VisualTask)
def save_draft_annotations(
    task_id: str, body: SaveDraftAnnotationsRequest
) -> VisualTask:
    """Persist human-edited draft annotations without marking ground truth verified."""
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    if task.image is None or task.image.width <= 0 or task.image.height <= 0:
        raise HTTPException(status_code=400, detail="Task has no valid image dimensions.")

    draft_entities = _build_scene_entities(
        body.entities, float(task.image.width), float(task.image.height), verified=False
    )
    task.draft_annotations = draft_entities
    task.entities = []
    task.questions = []
    task.ground_truth_verified = False
    task.annotation_verification_status = "draft"
    task.lifecycle_stage = "annotation_pending"
    repo.save(task)
    return task


@router.post("/{task_id}/annotations", response_model=VisualTask)
def verify_task_annotations(
    task_id: str, body: VerifyTaskAnnotationsRequest
) -> VisualTask:
    """Record independently verified annotations for a generated image and build questions."""
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    if task.image is None or task.image.width <= 0 or task.image.height <= 0:
        raise HTTPException(status_code=400, detail="Task has no valid image dimensions.")

    w = float(task.image.width)
    h = float(task.image.height)
    verified_entities: list[SceneEntity] = []

    if body.status == "verified":
        if not body.entities:
            raise HTTPException(
                status_code=400,
                detail="Provide at least one verified entity or set status='no_target_visible'.",
            )
        verified_entities = _build_scene_entities(body.entities, w, h, verified=True)

    task.entities = verified_entities
    task.draft_annotations = list(verified_entities)
    task.ground_truth_verified = True
    task.annotation_verification_status = body.status
    if body.status == "verified":
        try:
            task.questions = QuestionGenerator().generate_strict(
                entities=verified_entities,
                requested_capability=task.config.capability,
                max_questions=5,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        task.questions = []
    task.lifecycle_stage = (
        "benchmark_ready"
        if (body.status == "verified" and len(task.questions) > 0)
        else "annotation_verified"
    )
    image_path = repo.get_image_path(task_id)
    task.validation = TaskValidator().validate(
        task,
        image_path=image_path,
        human_review_status="approved" if body.status == "verified" else "flagged",
        human_review_notes=body.notes,
    )
    repo.save(task)
    return task
