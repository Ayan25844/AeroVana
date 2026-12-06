from __future__ import annotations

import math
from dataclasses import dataclass

from app.schemas.scene import Capability
from app.schemas.task import SceneEntity, VisualQuestion
from app.services.reference_answer import ReferenceAnswerEngine


@dataclass
class _CandidateQuestion:
    template_key: str
    capability: Capability
    question_text: str
    target_ids: list[str] | None = None


class QuestionGenerator:
    """Generates scene-specific visual questions from ground-truth entities."""

    def __init__(self, answer_engine: ReferenceAnswerEngine | None = None):
        self.answer_engine = answer_engine or ReferenceAnswerEngine()

    def generate(
        self,
        entities: list[SceneEntity],
        requested_capability: Capability = "mixed",
        max_questions: int = 5,
    ) -> list[VisualQuestion]:
        candidates = self._build_candidates(entities)
        if not candidates:
            return []

        if requested_capability != "mixed":
            primary = [c for c in candidates if c.capability == requested_capability]
            secondary = [c for c in candidates if c.capability != requested_capability]
            ordered = primary + secondary
        else:
            ordered = candidates

        selected = ordered[:max_questions]
        questions: list[VisualQuestion] = []

        for idx, cand in enumerate(selected, start=1):
            computed = self.answer_engine.compute_for_template(
                cand.template_key,
                entities,
                target_ids=cand.target_ids,
            )
            if not computed.evidence_entity_ids:
                # Never emit a question without visual evidence
                continue

            questions.append(
                VisualQuestion(
                    id=f"q_{idx}",
                    question=cand.question_text,
                    capability=cand.capability,
                    reference_answer=computed.canonical_answer,
                    human_readable_answer=computed.human_readable_answer,
                    evidence_entity_ids=computed.evidence_entity_ids,
                    answer_type=computed.answer_type,
                    scoring_method=computed.scoring_method,
                    validation_status="pending",
                )
            )
        return questions

    def generate_strict(
        self,
        entities: list[SceneEntity],
        requested_capability: Capability = "mixed",
        max_questions: int = 5,
    ) -> list[VisualQuestion]:
        """Generate questions or raise an explanatory ValueError if none can be produced."""
        if not entities:
            raise ValueError("Cannot generate questions: no verified entities are present.")
        questions = self.generate(
            entities=entities,
            requested_capability=requested_capability,
            max_questions=max_questions,
        )
        if not questions:
            classes = sorted({e.object_class for e in entities})
            raise ValueError(
                f"QuestionGenerator produced zero questions for verified entity classes {classes}; "
                "verify entity classes and visibility."
            )
        return questions

    def _build_candidates(self, entities: list[SceneEntity]) -> list[_CandidateQuestion]:
        candidates: list[_CandidateQuestion] = []
        people = [e for e in entities if e.object_class == "person" and (e.ground_truth_verified or e.visibility != "submerged")]
        buildings = [e for e in entities if e.object_class == "building" and (e.ground_truth_verified or e.visibility != "submerged")]
        boats = [e for e in entities if e.object_class == "rescue_boat" and (e.ground_truth_verified or e.visibility != "submerged")]
        roads = [e for e in entities if e.object_class == "road_segment" and (e.ground_truth_verified or e.visibility != "submerged")]

        # 1. Object counting
        if people:
            candidates.append(
                _CandidateQuestion(
                    template_key="count_visible_people",
                    capability="object_counting",
                    question_text="How many people are visibly stranded in this scene?",
                )
            )
        if boats:
            candidates.append(
                _CandidateQuestion(
                    template_key="count_rescue_boats",
                    capability="object_counting",
                    question_text="How many rescue boats are visible in the flooded area?",
                )
            )
            if not people and not roads:
                candidates.extend(
                    [
                        _CandidateQuestion(
                            template_key="rescue_boat_present",
                            capability="object_counting",
                            question_text="Is there a visible rescue boat in the flooded scene?",
                        ),
                        _CandidateQuestion(
                            template_key="locate_rescue_boat",
                            capability="spatial_reasoning",
                            question_text="Provide the normalized bounding box {x, y, width, height} of the visible rescue boat.",
                        ),
                        _CandidateQuestion(
                            template_key="rescue_boat_occluded",
                            capability="occlusion_visibility",
                            question_text="Is the visible rescue boat partially submerged or occluded?",
                        ),
                        _CandidateQuestion(
                            template_key="rescue_boat_visibility_level",
                            capability="occlusion_visibility",
                            question_text="What is the visibility status of the rescue boat (visible, partially_visible, or submerged)?",
                        ),
                    ]
                )

        # 2. Spatial reasoning
        if people and buildings:
            # Find a person with an explicit left_of or right_of relationship to a building
            spatial_pair = None
            for p in people:
                for rel in p.relationships:
                    if rel.type in ("left_of", "right_of"):
                        spatial_pair = (p.id, rel.target_id)
                        break
                if spatial_pair:
                    break
            if spatial_pair:
                candidates.append(
                    _CandidateQuestion(
                        template_key="person_side_of_building",
                        capability="spatial_reasoning",
                        question_text="Is the stranded person located to the left or right of the nearby building?",
                        target_ids=[spatial_pair[0], spatial_pair[1]],
                    )
                )

        # 3. Occlusion and visibility
        if people:
            candidates.append(
                _CandidateQuestion(
                    template_key="person_partially_obscured",
                    capability="occlusion_visibility",
                    question_text="Is any visible person partially obscured by another object?",
                )
            )

        # 4. Obstacle identification
        if roads:
            candidates.append(
                _CandidateQuestion(
                    template_key="road_blocked_by_debris",
                    capability="obstacle_identification",
                    question_text="Is the visible road segment blocked by debris?",
                )
            )

        # 5. Cross-object reasoning
        if people and boats:
            boat = boats[0]
            closest = min(
                people,
                key=lambda p: math.hypot(p.center.x - boat.center.x, p.center.y - boat.center.y),
            )
            candidates.append(
                _CandidateQuestion(
                    template_key="closest_person_side_to_boat",
                    capability="cross_object_reasoning",
                    question_text="Is the visible person closest to the rescue boat located to the left or right of the boat?",
                    target_ids=[closest.id, boat.id],
                )
            )

        # 6. Generic multi-entity verified annotations (human, animal, rescue_vessel, rescue_vehicle)
        generic_classes = ("human", "animal", "rescue_vessel", "rescue_vehicle")
        generic_entities = [
            e for e in entities
            if e.object_class in generic_classes
            and (e.ground_truth_verified or e.visibility != "submerged")
        ]
        if generic_entities:
            present_classes = sorted({e.object_class for e in generic_entities})
            for cls_name in present_classes:
                label = cls_name.replace("_", " ")
                candidates.append(
                    _CandidateQuestion(
                        template_key="count_entity_class",
                        capability="object_counting",
                        question_text=f"How many visible {label} instances are in this flood scene?",
                        target_ids=[cls_name],
                    )
                )
                candidates.append(
                    _CandidateQuestion(
                        template_key="entity_class_present",
                        capability="object_counting",
                        question_text=f"Is there at least one visible {label} in the scene?",
                        target_ids=[cls_name],
                    )
                )
            primary = generic_entities[0]
            candidates.append(
                _CandidateQuestion(
                    template_key="locate_entity",
                    capability="spatial_reasoning",
                    question_text=f"Provide the normalized bounding box {{x, y, width, height}} of {primary.id} ({primary.object_class.replace('_', ' ')}).",
                    target_ids=[primary.id],
                )
            )
            candidates.append(
                _CandidateQuestion(
                    template_key="entity_occluded",
                    capability="occlusion_visibility",
                    question_text=f"Is {primary.id} ({primary.object_class.replace('_', ' ')}) partially occluded or submerged?",
                    target_ids=[primary.id],
                )
            )
            candidates.append(
                _CandidateQuestion(
                    template_key="entity_visibility_level",
                    capability="occlusion_visibility",
                    question_text=f"What is the visibility status of {primary.id} (visible, partially_visible, or submerged)?",
                    target_ids=[primary.id],
                )
            )
            if len(generic_entities) > 1:
                candidates.append(
                    _CandidateQuestion(
                        template_key="total_rescue_targets",
                        capability="cross_object_reasoning",
                        question_text="How many total visible humans, animals, rescue vessels, and vehicles are present in the scene?",
                    )
                )

        return candidates
