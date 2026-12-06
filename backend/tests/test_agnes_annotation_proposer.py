from __future__ import annotations

import json
from pathlib import Path

import httpx
from PIL import Image
import pytest

from app.services.agnes_annotation_proposer import (
    AgnesAnnotationProposer,
    AgnesProposalConfigError,
    AgnesProposalResponseError,
)
from scripts.propose_annotations import main as cli_main


def _create_sample_image(path: Path, size: tuple[int, int] = (800, 600)) -> Path:
    Image.new("RGB", size, color=(65, 95, 110)).save(path, format="PNG")
    return path


def _mock_chat_client(content: str, status_code: int = 200) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if status_code != 200:
            return httpx.Response(status_code=status_code, text="upstream error")
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "model": "agnes-3.0-flash",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
            },
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_missing_api_key_raises_config_error(tmp_path: Path) -> None:
    img_path = _create_sample_image(tmp_path / "scene.png")
    proposer = AgnesAnnotationProposer(api_key="")
    with pytest.raises(AgnesProposalConfigError, match="AGNES_API_KEY"):
        proposer.propose(img_path)


def test_propose_parses_fenced_json_and_never_marks_ground_truth_verified(tmp_path: Path) -> None:
    img_path = _create_sample_image(tmp_path / "flood_scene.png", size=(1024, 768))
    payload = {
        "detections": [
            {
                "object_id": "human_1",
                "object_class": "human",
                "bounding_box": [0.12, 0.25, 0.18, 0.36],
                "visibility": "partial",
                "confidence": 0.91,
                "notes": "person on rooftop",
            },
            {
                "object_id": "boat_1",
                "object_class": "rescue_vessel",
                "bounding_box": [0.55, 0.60, 0.72, 0.71],
                "visibility": "full",
                "confidence": 0.96,
            },
        ],
        "uncertain_detections": [
            {"label": "distant figure", "reason": "low contrast near tree line"}
        ],
        "missing_detections_note": "Second person may be obscured behind chimney.",
        "potential_hallucinations": ["dark floating debris near bottom-left"],
    }
    fenced = f"```json\n{json.dumps(payload)}\n```"
    client = _mock_chat_client(fenced)
    proposer = AgnesAnnotationProposer(api_key="test-key", http_client=client)

    result = proposer.propose(img_path)
    assert result.ground_truth_verified is False
    assert result.proposal_status == "unverified_ai_proposal"
    assert result.image_width == 1024
    assert result.image_height == 768
    assert len(result.detections) == 2
    assert result.detections[0].object_class == "human"
    assert result.detections[1].object_class == "rescue_vessel"
    assert len(result.uncertain_detections) == 1
    assert result.missing_detections_note == "Second person may be obscured behind chimney."
    assert result.potential_hallucinations == ["dark floating debris near bottom-left"]
    assert result.validation_warnings == []


def test_invalid_coordinates_and_unknown_classes_are_flagged_not_accepted(tmp_path: Path) -> None:
    img_path = _create_sample_image(tmp_path / "bad_boxes.png")
    payload = {
        "detections": [
            {
                "object_id": "bad_order",
                "object_class": "human",
                "bounding_box": [0.5, 0.2, 0.3, 0.6],
                "visibility": "full",
                "confidence": 0.8,
            },
            {
                "object_id": "out_of_range",
                "object_class": "animal",
                "bounding_box": [-0.1, 0.2, 1.2, 0.6],
                "visibility": "full",
                "confidence": 0.7,
            },
            {
                "object_id": "bad_class",
                "object_class": "helicopter",
                "bounding_box": [0.1, 0.1, 0.3, 0.3],
                "visibility": "full",
                "confidence": 0.9,
            },
        ],
        "uncertain_detections": [],
        "missing_detections_note": None,
        "potential_hallucinations": [],
    }
    client = _mock_chat_client(json.dumps(payload))
    proposer = AgnesAnnotationProposer(api_key="test-key", http_client=client)

    result = proposer.propose(img_path)
    assert result.detections == []
    assert len(result.uncertain_detections) == 3
    assert len(result.validation_warnings) == 3


def test_http_error_redacts_api_key(tmp_path: Path) -> None:
    img_path = _create_sample_image(tmp_path / "err.png")
    secret = "secret-agnes-token-123"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=f"bad token {secret}")

    proposer = AgnesAnnotationProposer(
        api_key=secret,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(AgnesProposalResponseError) as exc_info:
        proposer.propose(img_path)
    assert secret not in str(exc_info.value)


def test_cli_writes_json_preview_and_report(tmp_path: Path) -> None:
    img_path = _create_sample_image(tmp_path / "sample_task.png", size=(640, 480))
    out_dir = tmp_path / "out"
    payload = {
        "detections": [
            {
                "object_id": "vessel_1",
                "object_class": "rescue_vessel",
                "bounding_box": [0.25, 0.30, 0.50, 0.55],
                "visibility": "full",
                "confidence": 0.94,
            }
        ],
        "uncertain_detections": [],
        "missing_detections_note": None,
        "potential_hallucinations": [],
    }
    proposer = AgnesAnnotationProposer(
        api_key="test-key",
        http_client=_mock_chat_client(json.dumps(payload)),
    )

    rc = cli_main([str(img_path), "--output-dir", str(out_dir)], proposer=proposer)
    assert rc == 0

    json_file = out_dir / "sample_task_proposals.json"
    preview_file = out_dir / "sample_task_preview.png"
    report_file = out_dir / "sample_task_report.md"
    assert json_file.is_file()
    assert preview_file.is_file()
    assert report_file.is_file()

    with Image.open(preview_file) as preview:
        assert preview.size == (640, 480)
    saved = json.loads(json_file.read_text(encoding="utf-8"))
    assert saved["ground_truth_verified"] is False
    assert len(saved["detections"]) == 1
    assert "UNVERIFIED" in report_file.read_text(encoding="utf-8").upper()
