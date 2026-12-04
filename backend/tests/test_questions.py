from __future__ import annotations

from app.schemas.scene import SceneConfig
from app.services.ground_truth import GroundTruthEngine
from app.services.question_generator import QuestionGenerator
from app.services.scene_planner import ScenePlanner


def test_questions_generated_from_visual_evidence() -> None:
    planner = ScenePlanner()
    gt = GroundTruthEngine()
    qgen = QuestionGenerator()

    scene = planner.plan(
        SceneConfig(
            environment="rural_village",
            capability="mixed",
            seed=555,
            num_people=3,
            num_buildings=2,
            num_boats=1,
            num_roads=1,
            num_debris=2,
        )
    )
    entities = gt.build_entities(scene)
    entity_ids = {e.id for e in entities}

    questions = qgen.generate(entities, requested_capability="mixed", max_questions=5)
    assert 3 <= len(questions) <= 5

    for q in questions:
        assert q.reference_answer != ""
        assert len(q.evidence_entity_ids) >= 1
        assert all(eid in entity_ids for eid in q.evidence_entity_ids)


def test_no_questions_created_when_required_objects_absent() -> None:
    planner = ScenePlanner()
    gt = GroundTruthEngine()
    qgen = QuestionGenerator()

    scene = planner.plan(
        SceneConfig(
            environment="agricultural_region",
            seed=99,
            num_people=0,
            num_buildings=0,
            num_boats=0,
            num_roads=0,
            num_debris=0,
            num_trees=2,
        )
    )
    entities = gt.build_entities(scene)
    questions = qgen.generate(entities, requested_capability="mixed", max_questions=5)
    assert questions == []
