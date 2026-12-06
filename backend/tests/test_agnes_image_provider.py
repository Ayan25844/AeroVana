from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import httpx
from PIL import Image
import pytest

from app.providers.image.agnes_image_provider import (
    AGNES_IMAGES_ENDPOINT,
    AgnesAuthError,
    AgnesConfigError,
    AgnesEditRequest,
    AgnesImageProvider,
    AgnesResponseError,
    AgnesTimeoutError,
)


def _make_png_bytes(width: int = 1024, height: int = 768) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(90, 110, 100)).save(buf, format="PNG")
    return buf.getvalue()


def test_agnes_auth_endpoint_request_structure_and_b64_success(tmp_path: Path) -> None:
    input_img = tmp_path / "0051.jpg"
    Image.new("RGB", (64, 48), color=(50, 80, 90)).save(input_img, format="JPEG")

    out_bytes = _make_png_bytes(1024, 768)
    out_b64 = base64.b64encode(out_bytes).decode("ascii")
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "created": 1765000000,
                "data": [{"b64_json": out_b64}],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = AgnesImageProvider(api_key="agnes_secret_123", http_client=client)
    res = provider.edit_image(
        AgnesEditRequest(
            prompt="Add one orange rescue boat",
            image_path=input_img,
            resolution="1K",
            aspect_ratio="4:3",
        )
    )

    assert len(captured) == 1
    req = captured[0]
    assert str(req.url) == AGNES_IMAGES_ENDPOINT
    assert req.headers["Authorization"] == "Bearer agnes_secret_123"

    body = json.loads(req.content.decode("utf-8"))
    assert body["model"] == "agnes-image-2.5-flash"
    assert body["prompt"] == "Add one orange rescue boat"
    assert body["extra_body"]["image"].startswith("data:image/jpeg;base64,")
    assert body["extra_body"]["response_format"] == "b64_json"
    assert body["extra_body"]["resolution"] == "1K"
    assert body["extra_body"]["aspect_ratio"] == "4:3"

    assert res.width == 1024
    assert res.height == 768
    assert res.image_format == "PNG"
    assert res.image_bytes == out_bytes
    assert res.model_id == "agnes-image-2.5-flash"
    assert res.input_filename == "0051.jpg"


def test_agnes_invalid_image_response(tmp_path: Path) -> None:
    input_img = tmp_path / "in.jpg"
    Image.new("RGB", (32, 32)).save(input_img, format="JPEG")

    bad_b64 = base64.b64encode(b"corrupt-bytes").decode("ascii")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"data": [{"b64_json": bad_b64}]})
        )
    )
    provider = AgnesImageProvider(api_key="tok", http_client=client)
    with pytest.raises(AgnesResponseError, match="invalid or corrupt image"):
        provider.edit_image(AgnesEditRequest(prompt="test", image_path=input_img))


def test_agnes_missing_api_key(tmp_path: Path) -> None:
    input_img = tmp_path / "in.jpg"
    Image.new("RGB", (32, 32)).save(input_img, format="JPEG")

    provider = AgnesImageProvider(api_key="")
    with pytest.raises(AgnesConfigError, match="AGNES_API_KEY"):
        provider.edit_image(AgnesEditRequest(prompt="test", image_path=input_img))


def test_agnes_api_errors_and_no_credential_leakage(tmp_path: Path) -> None:
    input_img = tmp_path / "in.jpg"
    Image.new("RGB", (32, 32)).save(input_img, format="JPEG")
    secret = "super_secret_agnes_key_999"

    # 401 auth failure
    c_auth = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(401, text=f"bad key {secret}"))
    )
    p_auth = AgnesImageProvider(api_key=secret, http_client=c_auth)
    with pytest.raises(AgnesAuthError) as auth_exc:
        p_auth.edit_image(AgnesEditRequest(prompt="test", image_path=input_img))
    assert secret not in str(auth_exc.value)

    # 500 server error with secret echoed in body must be redacted
    c_500 = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(500, text=f"Upstream error for token {secret}")
        )
    )
    p_500 = AgnesImageProvider(api_key=secret, http_client=c_500)
    with pytest.raises(AgnesResponseError) as err_500:
        p_500.edit_image(AgnesEditRequest(prompt="test", image_path=input_img))
    assert secret not in str(err_500.value)
    assert "[REDACTED]" in str(err_500.value)

    # Timeout
    def raise_timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    c_to = httpx.Client(transport=httpx.MockTransport(raise_timeout))
    p_to = AgnesImageProvider(api_key=secret, timeout_seconds=180.0, http_client=c_to)
    with pytest.raises(AgnesTimeoutError, match="180.0s"):
        p_to.edit_image(AgnesEditRequest(prompt="test", image_path=input_img))
