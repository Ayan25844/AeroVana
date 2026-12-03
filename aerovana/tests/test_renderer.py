from __future__ import annotations

from app.renderers.procedural_flood_renderer import ProceduralFloodRenderer
from app.schemas.scene import SceneConfig
from app.services.scene_planner import ScenePlanner


def test_scene_generation_and_reproducibility() -> None:
    planner = ScenePlanner()
    renderer = ProceduralFloodRenderer()

    cfg = SceneConfig(
        environment="rural_village",
        flood_severity="moderate",
        weather="clear",
        camera_perspective="aerial_drone",
        seed=42,
    )
    scene_a = planner.plan(cfg)
    scene_b = planner.plan(cfg)

    img_a = renderer.render(scene_a)
    img_b = renderer.render(scene_b)

    assert img_a.size == (scene_a.width, scene_a.height)
    assert img_a.tobytes() == img_b.tobytes(), "Same seed must produce identical rendered image"


def test_different_seeds_produce_different_scenes() -> None:
    planner = ScenePlanner()
    renderer = ProceduralFloodRenderer()

    scene_1 = planner.plan(SceneConfig(environment="urban_settlement", seed=100))
    scene_2 = planner.plan(SceneConfig(environment="urban_settlement", seed=200))

    img_1 = renderer.render(scene_1)
    img_2 = renderer.render(scene_2)

    assert img_1.tobytes() != img_2.tobytes()


def test_weather_and_perspective_variants() -> None:
    planner = ScenePlanner()
    renderer = ProceduralFloodRenderer()

    for weather in ("clear", "overcast", "heavy_rainfall", "foggy"):
        cfg = SceneConfig(
            environment="flooded_highway",
            flood_severity="severe",
            weather=weather,  # type: ignore[arg-type]
            camera_perspective="oblique_aerial",
            seed=77,
        )
        scene = planner.plan(cfg)
        img = renderer.render(scene)
        assert img.mode == "RGB"
        assert img.size == (1024, 768)
