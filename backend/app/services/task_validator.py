from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from app.schemas.task import (
    HumanReviewStatus,
    SceneEntity,
    ValidationCheck,
    ValidationReport,
    ValidationStatus,
    VisualQuestion,
    VisualTask,
)
from app.services.reference_answer import ReferenceAnswerEngine


class TaskValidator:
    """Runs automated consistency & evidence validation checks on a generated VisualTask."""

    def __init__(self, answer_engine: ReferenceAnswerEngine | None = None):
        self.answer_engine = answer_engine or ReferenceAnswerEngine()

    def validate(
        self,
        task: VisualTask,
        image_path: Path | None,
        human_review_status: HumanReviewStatus = "unreviewed",
        human_review_notes: str | None = None,
    ) -> ValidationReport:
        checks: list[ValidationCheck] = []
        entity_map: dict[str, SceneEntity] = {e.id: e for e in task.entities}

        # 1. Image file exists and can be opened
        opened_size: tuple[int, int] | None = None
        if image_path is not None and image_path.exists():
            try:
                with Image.open(image_path) as img:
                    img.verify()
                with Image.open(image_path) as img:
                    opened_size = img.size
                checks.append(
                    ValidationCheck(
                        id="image_exists",
                        label="Image file exists and is readable",
                        status="passed",
                        detail=f"Opened {image_path.name} successfully.",
                    )
                )
            except Exception as exc:
                checks.append(
                    ValidationCheck(
                        id="image_exists",
                        label="Image file exists and is readable",
                        status="failed",
                        detail=f"Failed to open image: {exc}",
                    )
                )
        else:
            checks.append(
                ValidationCheck(
                    id="image_exists",
                    label="Image file exists and is readable",
                    status="failed",
                    detail="Image file does not exist on disk.",
                )
            )

        # 2. Image dimensions are valid
        if (
            task.image is not None
            and task.image.width > 0
            and task.image.height > 0
            and (opened_size is None or opened_size == (task.image.width, task.image.height))
        ):
            checks.append(
                ValidationCheck(
                    id="image_dimensions",
                    label="Image dimensions match metadata",
                    status="passed",
                    detail=f"{task.image.width}x{task.image.height} px",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    id="image_dimensions",
                    label="Image dimensions match metadata",
                    status="failed",
                    detail=f"Metadata dimensions {task.image} do not match opened image {opened_size}.",
                )
            )

        # 3. Scene metadata is structurally valid
        if task.config is not None and len(task.entities) > 0:
            checks.append(
                ValidationCheck(
                    id="scene_metadata",
                    label="Scene metadata is structurally valid",
                    status="passed",
                    detail=f"{len(task.entities)} scene entities recorded.",
                )
            )
        elif task.source_background_id is not None and not task.ground_truth_verified:
            checks.append(
                ValidationCheck(
                    id="scene_metadata",
                    label="Scene metadata is structurally valid",
                    status="warning",
                    detail="Generated image is awaiting independent annotation verification; no synthetic entities assumed.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    id="scene_metadata",
                    label="Scene metadata is structurally valid",
                    status="failed",
                    detail="Scene contains no entities or invalid config.",
                )
            )

        # 4. Every referenced entity in relationships exists
        missing_rel_targets: list[str] = []
        for ent in task.entities:
            for rel in ent.relationships:
                if rel.target_id not in entity_map:
                    missing_rel_targets.append(f"{ent.id}->{rel.target_id}")
        checks.append(
            ValidationCheck(
                id="relationship_targets",
                label="All relationship target entities exist",
                status="passed" if not missing_rel_targets else "failed",
                detail=None if not missing_rel_targets else f"Missing targets: {', '.join(missing_rel_targets)}",
            )
        )

        # 5. Evidence entity IDs belong to the generated scene
        missing_evidence: list[str] = []
        for q in task.questions:
            for eid in q.evidence_entity_ids:
                if eid not in entity_map:
                    missing_evidence.append(f"{q.id}:{eid}")
        checks.append(
            ValidationCheck(
                id="evidence_membership",
                label="Question evidence entity IDs belong to scene",
                status="passed" if not missing_evidence else "failed",
                detail=None if not missing_evidence else f"Unknown evidence IDs: {', '.join(missing_evidence)}",
            )
        )

        # 6. Bounding boxes are within image dimensions
        img_w = task.image.width if task.image else 0
        img_h = task.image.height if task.image else 0
        out_of_bounds: list[str] = []
        for ent in task.entities:
            b = ent.bounding_box
            nb = ent.normalized_bounding_box
            if (
                b.x < 0
                or b.y < 0
                or b.width <= 0
                or b.height <= 0
                or (img_w > 0 and b.x + b.width > img_w)
                or (img_h > 0 and b.y + b.height > img_h)
                or not (0.0 <= nb.x <= 1.0 and 0.0 <= nb.y <= 1.0 and 0.0 <= nb.width <= 1.0 and 0.0 <= nb.height <= 1.0)
            ):
                out_of_bounds.append(ent.id)
        checks.append(
            ValidationCheck(
                id="bounding_boxes",
                label="Bounding boxes lie within image dimensions",
                status="passed" if not out_of_bounds else "failed",
                detail=None if not out_of_bounds else f"Out-of-bounds entities: {', '.join(out_of_bounds)}",
            )
        )

        # 7. Referenced objects are actually rendered and visible (or human-verified on the image)
        submerged_refs: list[str] = []
        for q in task.questions:
            for eid in q.evidence_entity_ids:
                ent = entity_map.get(eid)
                if ent is not None and ent.visibility == "submerged" and not ent.ground_truth_verified:
                    submerged_refs.append(f"{q.id}:{eid}")
        checks.append(
            ValidationCheck(
                id="referenced_visibility",
                label="Referenced evidence objects are rendered and visible",
                status="passed" if not submerged_refs else "failed",
                detail=None if not submerged_refs else f"Submerged evidence: {', '.join(submerged_refs)}",
            )
        )

        # 8. Questions have sufficient visual evidence
        no_evidence = [q.id for q in task.questions if len(q.evidence_entity_ids) == 0]
        awaiting_annotation = (
            not task.ground_truth_verified
            and task.annotation_verification_status in ("pending_verification", "draft")
        )
        if awaiting_annotation and len(task.questions) == 0:
            checks.append(
                ValidationCheck(
                    id="sufficient_evidence",
                    label="All questions have sufficient visual evidence",
                    status="pending",
                    detail="Awaiting human annotation approval before question generation.",
                )
            )
        else:
            checks.append(
                ValidationCheck(
                    id="sufficient_evidence",
                    label="All questions have sufficient visual evidence",
                    status="passed" if (len(task.questions) > 0 and not no_evidence) else "failed",
                    detail=(
                        f"{len(task.questions)} questions verified."
                        if (len(task.questions) > 0 and not no_evidence)
                        else f"Missing evidence for: {', '.join(no_evidence) or 'no questions generated'}"
                    ),
                )
            )

        # 9 & 10. Reference answers match deterministic ground truth & no unsupported questions
        bad_answers = self._verify_question_answers(task.questions, task.entities, entity_map)
        checks.append(
            ValidationCheck(
                id="reference_answers",
                label="Reference answers match deterministic ground truth",
                status="passed" if not bad_answers else "failed",
                detail=None if not bad_answers else f"Mismatched or unsupported questions: {', '.join(bad_answers)}",
            )
        )

        if any(c.status == "failed" for c in checks):
            overall_status: ValidationStatus = "failed"
        elif any(c.status == "pending" for c in checks):
            overall_status = "pending"
        else:
            overall_status = "passed"
        for q in task.questions:
            q.validation_status = "failed" if (
                not q.evidence_entity_ids
                or any(eid not in entity_map for eid in q.evidence_entity_ids)
                or q.id in bad_answers
            ) else "passed"

        return ValidationReport(
            status=overall_status,
            human_review_status=human_review_status,
            human_review_notes=human_review_notes,
            checks=checks,
            validated_at=datetime.now(timezone.utc).isoformat(),
        )

    def _verify_question_answers(
        self,
        questions: list[VisualQuestion],
        entities: list[SceneEntity],
        entity_map: dict[str, SceneEntity],
    ) -> list[str]:
        failures: list[str] = []
        for q in questions:
            if not q.question.strip() or not q.reference_answer.strip():
                failures.append(q.id)
                continue
            text = q.question.lower()
            try:
                if "how many people" in text:
                    expected = self.answer_engine.compute_for_template("count_visible_people", entities).canonical_answer
                elif "how many rescue boats" in text:
                    expected = self.answer_engine.compute_for_template("count_rescue_boats", entities).canonical_answer
                elif "partially obscured" in text:
                    expected = self.answer_engine.compute_for_template("person_partially_obscured", entities).canonical_answer
                elif "blocked by debris" in text:
                    expected = self.answer_engine.compute_for_template("road_blocked_by_debris", entities).canonical_answer
                elif "nearby building" in text and len(q.evidence_entity_ids) >= 2:
                    expected = self.answer_engine.compute_for_template(
                        "person_side_of_building", entities, target_ids=q.evidence_entity_ids[:2]
                    ).canonical_answer
                elif "closest to the rescue boat" in text and len(q.evidence_entity_ids) >= 2:
                    expected = self.answer_engine.compute_for_template(
                        "closest_person_side_to_boat", entities, target_ids=q.evidence_entity_ids[:2]
                    ).canonical_answer
                elif "is there a visible rescue boat" in text:
                    expected = self.answer_engine.compute_for_template("rescue_boat_present", entities).canonical_answer
                elif "normalized bounding box" in text and "rescue boat" in text:
                    expected = self.answer_engine.compute_for_template("locate_rescue_boat", entities).canonical_answer
                elif "rescue boat partially submerged or occluded" in text:
                    expected = self.answer_engine.compute_for_template("rescue_boat_occluded", entities).canonical_answer
                elif "visibility status of the rescue boat" in text:
                    expected = self.answer_engine.compute_for_template("rescue_boat_visibility_level", entities).canonical_answer
                elif "how many visible " in text and "instances are in this flood scene" in text:
                    cls_name = text.split("how many visible ", 1)[1].split(" instances", 1)[0].strip().replace(" ", "_")
                    expected = self.answer_engine.compute_for_template(
                        "count_entity_class", entities, target_ids=[cls_name]
                    ).canonical_answer
                elif "is there at least one visible " in text:
                    cls_name = text.split("is there at least one visible ", 1)[1].split(" in the scene", 1)[0].strip().replace(" ", "_")
                    expected = self.answer_engine.compute_for_template(
                        "entity_class_present", entities, target_ids=[cls_name]
                    ).canonical_answer
                elif "provide the normalized bounding box" in text and len(q.evidence_entity_ids) >= 1:
                    expected = self.answer_engine.compute_for_template(
                        "locate_entity", entities, target_ids=q.evidence_entity_ids[:1]
                    ).canonical_answer
                elif "partially occluded or submerged?" in text and len(q.evidence_entity_ids) >= 1:
                    expected = self.answer_engine.compute_for_template(
                        "entity_occluded", entities, target_ids=q.evidence_entity_ids[:1]
                    ).canonical_answer
                elif "what is the visibility status of " in text and len(q.evidence_entity_ids) >= 1:
                    expected = self.answer_engine.compute_for_template(
                        "entity_visibility_level", entities, target_ids=q.evidence_entity_ids[:1]
                    ).canonical_answer
                elif "total visible humans, animals, rescue vessels, and vehicles" in text:
                    expected = self.answer_engine.compute_for_template("total_rescue_targets", entities).canonical_answer
                else:
                    # Unknown or unsupported question template
                    failures.append(q.id)
                    continue

                if q.reference_answer.strip().lower() != expected.strip().lower():
                    failures.append(q.id)
            except Exception:
                failures.append(q.id)
        return failures
