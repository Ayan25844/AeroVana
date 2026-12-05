from __future__ import annotations

from app.schemas.scene import SceneConfig
from app.services.task_pipeline import TaskPipeline
from app.services.task_validator import TaskValidator


def test_validation_passes_on_valid_task(isolated_db: str) -> None:
    pipeline = TaskPipeline()
    task, image_path = pipeline.generate_task(SceneConfig(seed=321, capability="mixed"))

    assert task.validation is not None
    assert task.validation.status == "passed"
    assert task.validation.human_review_status == "unreviewed"
    assert all(c.status == "passed" for c in task.validation.checks)
    assert image_path.exists()


def test_validation_catches_inconsistent_metadata(isolated_db: str) -> None:
    pipeline = TaskPipeline()
    validator = TaskValidator()
    task, image_path = pipeline.generate_task(SceneConfig(seed=654, capability="mixed"))

    # Corrupt a bounding box and an evidence entity ID and a reference answer
    corrupted = task.model_copy(deep=True)
    corrupted.entities[0].bounding_box.x = -50.0
    corrupted.questions[0].evidence_entity_ids.append("non_existent_entity_999")
    corrupted.questions[0].reference_answer = "99999"

    report = validator.validate(corrupted, image_path=image_path)
    assert report.status == "failed"
    check_map = {c.id: c.status for c in report.checks}
    assert check_map["bounding_boxes"] == "failed"
    assert check_map["evidence_membership"] == "failed"
    assert check_map["reference_answers"] == "failed"


def test_validation_catches_missing_image(isolated_db: str) -> None:
    pipeline = TaskPipeline()
    validator = TaskValidator()
    task, image_path = pipeline.generate_task(SceneConfig(seed=777))
    image_path.unlink()

    report = validator.validate(task, image_path=image_path)
    assert report.status == "failed"
    check_map = {c.id: c.status for c in report.checks}
    assert check_map["image_exists"] == "failed"
