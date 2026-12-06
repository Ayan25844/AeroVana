from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.providers.vision.openrouter_provider import check_openrouter_key
from app.repositories.evaluation_repository import EvaluationRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.evaluation import EvaluationRequest, EvaluationResult, ManualEvaluationRequest
from app.services.evaluation import EvaluationService


router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("/run", response_model=EvaluationResult, status_code=status.HTTP_201_CREATED)
def run_evaluation(request: EvaluationRequest) -> EvaluationResult:
    task_repo = TaskRepository()
    task = task_repo.get(request.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{request.task_id}' not found.")

    image_path = task_repo.get_image_path(request.task_id)
    if image_path is None or not image_path.exists():
        raise HTTPException(
            status_code=400,
            detail=f"Task '{request.task_id}' does not have an accessible generated image.",
        )

    service = EvaluationService()
    try:
        result = service.evaluate_task(
            task=task,
            image_path=image_path,
            model_ids=request.model_ids,
            question_ids=request.question_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    eval_repo = EvaluationRepository()
    eval_repo.save(result)
    return result


@router.post("/manual", response_model=EvaluationResult, status_code=status.HTTP_201_CREATED)
def submit_manual_evaluation(request: ManualEvaluationRequest) -> EvaluationResult:
    """Score and persist manually submitted responses from external models."""
    task_repo = TaskRepository()
    task = task_repo.get(request.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{request.task_id}' not found.")

    service = EvaluationService()
    try:
        result = service.evaluate_manual_submission(
            task=task,
            model_id=request.model_id,
            model_name=request.model_name,
            responses=request.responses,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    eval_repo = EvaluationRepository()
    eval_repo.save(result)
    return result


@router.get("/diagnostics/openrouter-key")
def diagnose_openrouter_key() -> dict[str, object]:
    """Check OPENROUTER_API_KEY against /api/v1/key without exposing credentials."""
    return check_openrouter_key()


@router.get("/{evaluation_id}", response_model=EvaluationResult)
def get_evaluation(evaluation_id: str) -> EvaluationResult:
    eval_repo = EvaluationRepository()
    result = eval_repo.get(evaluation_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Evaluation '{evaluation_id}' not found.")
    return result
