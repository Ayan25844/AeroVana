from __future__ import annotations

import base64
import io
from pathlib import Path

import httpx
from PIL import Image
import pytest

from app.providers.image.cloudflare_flux_provider import (
    CloudflareAuthError,
    CloudflareConfigError,
    CloudflareFluxProvider,
    CloudflareQuotaError,
    CloudflareResponseError,
    CloudflareTimeoutError,
    FluxGenerationRequest,
)


def _make_valid_png_bytes(width: int = 1024, height: int = 768) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(210, 90, 40)).save(buf, format="PNG")
    return buf.getvalue()


def test_successful_response_parsing_and_image_validation() -> None:
    png_bytes = _make_valid_png_bytes(1024, 768)
    b64_img = base64.b64encode(png_bytes).decode("ascii")
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(
            200,
            json={"success": True, "errors": [], "messages": [], "result": {"image": b64_img}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = CloudflareFluxProvider(
        account_id="acct_123",
        api_token="secret_tok",
        http_client=client,
    )
    result = provider.generate(
        FluxGenerationRequest(prompt="orange rescue boat", width=1024, height=768, seed=42, guidance=3.5)
    )

    assert result.width == 1024
    assert result.height == 768
    assert result.image_format == "PNG"
    assert result.image_bytes == png_bytes
    assert result.seed == 42
    assert result.model_id == "@cf/black-forest-labs/flux-2-klein-4b"
    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.headers["Authorization"] == "Bearer secret_tok"
    assert req.headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert b'name="prompt"' in req.content
    assert b'name="seed"' in req.content


def test_reference_image_editing_multipart_upload(tmp_path: Path) -> None:
    ref_path = tmp_path / "ref.png"
    ref_path.write_bytes(_make_valid_png_bytes(64, 64))
    b64_img = base64.b64encode(_make_valid_png_bytes(1024, 768)).decode("ascii")
    captured_bodies: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_bodies.append(request.content)
        return httpx.Response(200, json={"success": True, "result": {"image": b64_img}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = CloudflareFluxProvider(account_id="acct", api_token="tok", http_client=client)
    res = provider.generate(
        FluxGenerationRequest(
            prompt="edit boat",
            width=1024,
            height=768,
            reference_image_paths=[ref_path],
        )
    )
    assert res.width == 1024
    assert b'name="input_image"' in captured_bodies[0]


def test_corrupt_image_bytes_rejected() -> None:
    bad_b64 = base64.b64encode(b"not-a-valid-image").decode("ascii")
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"success": True, "result": {"image": bad_b64}})
        )
    )
    provider = CloudflareFluxProvider(account_id="acct", api_token="tok", http_client=client)
    with pytest.raises(CloudflareResponseError, match="invalid or corrupt image"):
        provider.generate(FluxGenerationRequest(prompt="test"))


def test_http_authentication_failure() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(401, json={"success": False, "errors": [{"message": "Invalid token"}]})
        )
    )
    provider = CloudflareFluxProvider(account_id="acct", api_token="bad_secret_token", http_client=client)
    with pytest.raises(CloudflareAuthError) as exc_info:
        provider.generate(FluxGenerationRequest(prompt="test"))
    assert "bad_secret_token" not in str(exc_info.value)


def test_invalid_model_response() -> None:
    # success=False
    client1 = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"success": False, "errors": ["bad prompt"]})
        )
    )
    provider1 = CloudflareFluxProvider(account_id="acct", api_token="tok", http_client=client1)
    with pytest.raises(CloudflareResponseError, match="reported failure"):
        provider1.generate(FluxGenerationRequest(prompt="test"))

    # missing result.image
    client2 = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"success": True, "result": {}})
        )
    )
    provider2 = CloudflareFluxProvider(account_id="acct", api_token="tok", http_client=client2)
    with pytest.raises(CloudflareResponseError, match="missing 'result.image'"):
        provider2.generate(FluxGenerationRequest(prompt="test"))


def test_timeout_error() -> None:
    def raise_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = httpx.Client(transport=httpx.MockTransport(raise_timeout))
    provider = CloudflareFluxProvider(
        account_id="acct", api_token="tok", timeout_seconds=5.0, http_client=client
    )
    with pytest.raises(CloudflareTimeoutError, match="timed out after 5.0s"):
        provider.generate(FluxGenerationRequest(prompt="test"))


def test_daily_quota_exhaustion_does_not_retry() -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            429,
            json={"success": False, "errors": [{"message": "Daily Neurons quota exceeded"}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = CloudflareFluxProvider(account_id="acct", api_token="tok", http_client=client)
    with pytest.raises(CloudflareQuotaError, match="Do not retry automatically"):
        provider.generate(FluxGenerationRequest(prompt="test"))
    assert call_count == 1


def test_missing_credentials() -> None:
    provider = CloudflareFluxProvider(account_id="", api_token="")
    with pytest.raises(CloudflareConfigError, match="CLOUDFLARE_ACCOUNT_ID"):
        provider.generate(FluxGenerationRequest(prompt="test"))
