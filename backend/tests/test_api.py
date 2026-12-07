from __future__ import annotations

import asyncio

import httpx

from app.main import create_app


def test_end_to_end_api_workflow(isolated_db) -> None:
    async def _run() -> None:
        app = create_app()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Health
            health_resp = await client.get("/api/v1/health")
            assert health_resp.status_code == 200
            health_data = health_resp.json()
            assert health_data["status"] == "ok"
            assert health_data["environment"] == "development"
            assert health_data["image_provider"]["status"] == "available"
            database_status = next(item for item in health_data["pipeline"] if item["component"] == "database")
            assert database_status["status"] == "operational"

            backgrounds_resp = await client.get("/api/v1/backgrounds")
            assert backgrounds_resp.status_code == 200
            assert isinstance(backgrounds_resp.json(), list)

            key_diagnostic_resp = await client.get("/api/v1/evaluations/diagnostics/openrouter-key")
            assert key_diagnostic_resp.status_code == 200
            assert key_diagnostic_resp.json()["status"] == "api_key_missing"
            assert key_diagnostic_resp.json()["authenticated"] is False

            # 2. Generate one task
            gen_resp = await client.post(
                "/api/v1/tasks/generate",
                json={
                    "environment": "rural_village",
                    "flood_severity": "severe",
                    "weather": "heavy_rainfall",
                    "camera_perspective": "high_angle_drone",
                    "capability": "mixed",
                    "difficulty": "medium",
                    "seed": 2026,
                },
            )
            assert gen_resp.status_code == 201
            task = gen_resp.json()
            task_id = task["id"]
            assert task["status"] == "completed"
            assert task["validation"]["status"] == "passed"
            assert task["image"]["url"] == f"http://localhost:8000/generated/{task_id}.png"
            assert 3 <= len(task["questions"]) <= 5
            assert len(task["entities"]) > 0

            # 3. Verify generated image is served over HTTP
            img_resp = await client.get(f"/generated/{task_id}.png")
            assert img_resp.status_code == 200
            assert img_resp.headers["content-type"] == "image/png"

            # 4. List & Get task
            list_resp = await client.get("/api/v1/tasks")
            assert list_resp.status_code == 200
            assert any(t["id"] == task_id for t in list_resp.json())

            get_resp = await client.get(f"/api/v1/tasks/{task_id}")
            assert get_resp.status_code == 200
            assert get_resp.json()["id"] == task_id

            # 5. Re-validate & Human review
            val_resp = await client.post(f"/api/v1/tasks/{task_id}/validate")
            assert val_resp.status_code == 200
            assert val_resp.json()["validation"]["status"] == "passed"

            rev_resp = await client.post(
                f"/api/v1/tasks/{task_id}/human-review",
                json={"status": "approved", "notes": "Verified bounding boxes and questions."},
            )
            assert rev_resp.status_code == 200
            assert rev_resp.json()["validation"]["human_review_status"] == "approved"

            reviewed_task_resp = await client.get(f"/api/v1/tasks/{task_id}")
            assert reviewed_task_resp.status_code == 200
            assert reviewed_task_resp.json()["validation"]["human_review_status"] == "approved"
            assert reviewed_task_resp.json()["validation"]["human_review_notes"] == "Verified bounding boxes and questions."

            # 6. Run Evaluation with mock model
            eval_resp = await client.post(
                "/api/v1/evaluations/run",
                json={"task_id": task_id, "model_ids": ["mock-vision-v1", "mock-vision-noisy"]},
            )
            assert eval_resp.status_code == 201
            ev = eval_resp.json()
            eval_id = ev["id"]
            assert ev["status"] == "completed"
            assert len(ev["answers"]) == len(task["questions"]) * 2

            get_eval_resp = await client.get(f"/api/v1/evaluations/{eval_id}")
            assert get_eval_resp.status_code == 200
            assert get_eval_resp.json()["id"] == eval_id

            # 7. Analytics summary
            analytics_resp = await client.get("/api/v1/analytics/summary")
            assert analytics_resp.status_code == 200
            summary = analytics_resp.json()
            assert summary["totals"]["tasks"] >= 1
            assert summary["totals"]["validated_tasks"] >= 1
            assert summary["totals"]["evaluation_runs"] >= 1
            assert summary["totals"]["overall_accuracy"] is not None

    asyncio.run(_run())


def test_health_degrades_when_database_is_unavailable(isolated_db, monkeypatch) -> None:
    monkeypatch.setattr("app.api.routes.health.check_connection", lambda: False)

    async def _run() -> None:
        app = create_app()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/health")
            assert response.status_code == 200
            health_data = response.json()
            assert health_data["status"] == "degraded"
            database_status = next(item for item in health_data["pipeline"] if item["component"] == "database")
            assert database_status["status"] == "unavailable"

    asyncio.run(_run())
