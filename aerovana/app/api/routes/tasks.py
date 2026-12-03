from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.repositories.task_repository import TaskRepository
from app.schemas.scene import SceneConfig
from app.schemas.task import HumanReviewRequest, TaskSummary, VisualTask
from app.services.task_pipeline import TaskPipeline
from app.services.task_validator import TaskValidator


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/generate", response_model=VisualTask, status_code=status.HTTP_201_CREATED)
async def generate_task(config: SceneConfig) -> VisualTask:
    """Generate exactly one synthetic flood-rescue visual task on demand."""
    pipeline = TaskPipeline()
    task, _ = pipeline.generate_task(config)
    return task


@router.get("", response_model=list[TaskSummary])
async def list_tasks(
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
async def get_task(task_id: str) -> VisualTask:
    repo = TaskRepository()
    task = repo.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return task


@router.post("/{task_id}/validate", response_model=VisualTask)
async def validate_task(task_id: str) -> VisualTask:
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
    repo.save(task, image_path=image_path)
    return task


@router.post("/{task_id}/human-review", response_model=VisualTask)
async def submit_human_review(task_id: str, body: HumanReviewRequest) -> VisualTask:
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

    repo.save(task, image_path=image_path)
    return task
