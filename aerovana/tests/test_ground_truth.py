from __future__ import annotations

from app.schemas.scene import SceneConfig
from app.services.ground_truth import GroundTruthEngine
from app.services.scene_planner import ScenePlanner


def test_ground_truth_coordinates_and_normalization() -> None:
    planner = ScenePlanner()
    gt = GroundTruthEngine()

    scene = planner.plan(
        SceneConfig(
            environment="rural_village",
            flood_severity="moderate",
            capability="mixed",
            seed=1234,
            num_people=3,
            num_buildings=3,
            num_boats=2,
        )
    )
    entities = gt.build_entities(scene)
    assert len(entities) > 0

    entity_ids = {e.id for e in entities}
    for ent in entities:
        b = ent.bounding_box
        nb = ent.normalized_bounding_box
        assert 0.0 <= b.x < scene.width
        assert 0.0 <= b.y < scene.height
        assert b.x + b.width <= scene.width
        assert b.y + b.height <= scene.height
        assert 0.0 <= nb.x <= 1.0
        assert 0.0 <= nb.y <= 1.0
        assert 0.0 < nb.width <= 1.0
        assert 0.0 < nb.height <= 1.0
        assert 0.0 <= ent.center.x <= 1.0
        assert 0.0 <= ent.center.y <= 1.0

        for rel in ent.relationships:
            assert rel.target_id in entity_ids
