from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from app.core.config import get_settings


DEFAULT_FLUX_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
CLOUDFLARE_API_BASE = "https://api.cloudflare.com/client/v4"


class CloudflareProviderError(RuntimeError):
    """Base error for Cloudflare Workers AI image generation failures."""


class CloudflareConfigError(CloudflareProviderError):
    """Raised when required Cloudflare credentials are missing."""


class CloudflareAuthError(CloudflareProviderError):
    """Raised on HTTP 401/403 authentication or permission errors."""


class CloudflareQuotaError(CloudflareProviderError):
    """Raised when daily free-tier Neurons quota is exhausted or billing is required."""


class CloudflareTimeoutError(CloudflareProviderError):
    """Raised when the Cloudflare Workers AI request times out."""


class CloudflareResponseError(CloudflareProviderError):
    """Raised when Cloudflare returns an invalid payload or corrupt image."""


class FluxGenerationRequest(BaseModel):
    """Parameters for Cloudflare Workers AI FLUX.2 Klein 4B generation."""

    prompt: str = Field(min_length=1)
    width: int = Field(default=1024, ge=256, le=2048)
    height: int = Field(default=768, ge=256, le=2048)
    seed: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)
    guidance: Optional[float] = Field(default=None, ge=0.0, le=20.0)
    reference_image_paths: list[Path] = Field(default_factory=list, max_length=4)


@dataclass(frozen=True)
class FluxGenerationResult:
    """Validated image bytes and non-sensitive generation metadata."""

    image_bytes: bytes
    image_format: str
    width: int
    height: int
    model_id: str
    prompt: str
    seed: Optional[int]
    guidance: Optional[float]
    generated_at: str
    provider: str = "cloudflare_workers_ai"


def _is_quota_or_billing_error(status_code: int, body_text: str) -> bool:
    if status_code in (402, 429):
        return True
    lower = body_text.lower()
    return any(
        token in lower
        for token in ("quota", "neuron", "daily limit", "rate limit", "billing", "exceeded")
    )


def _validate_image_bytes(raw_bytes: bytes) -> tuple[int, int, str]:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            width, height = img.size
            fmt = (img.format or "PNG").upper()
            return width, height, fmt
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise CloudflareResponseError(
            f"Cloudflare returned invalid or corrupt image data: {exc}"
        ) from exc


class CloudflareFluxProvider:
    """Cloudflare Workers AI client for @cf/black-forest-labs/flux-2-klein-4b."""

    provider = "cloudflare_workers_ai"

    def __init__(
        self,
        account_id: Optional[str] = None,
        api_token: Optional[str] = None,
        model_id: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        http_client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self._account_id = account_id if account_id is not None else settings.cloudflare_account_id
        self._api_token = api_token if api_token is not None else settings.cloudflare_api_token
        self.model_id = (model_id or settings.cloudflare_flux_model or DEFAULT_FLUX_MODEL).strip()
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.cloudflare_timeout_seconds
        )
        self._http_client = http_client

    def _resolve_credentials(self) -> tuple[str, str]:
        account_id = (self._account_id or "").strip()
        api_token = (self._api_token or "").strip()
        if not account_id or not api_token:
            raise CloudflareConfigError(
                "Missing Cloudflare credentials. Set CLOUDFLARE_ACCOUNT_ID and "
                "CLOUDFLARE_API_TOKEN in the backend environment."
            )
        return account_id, api_token

    def endpoint_url(self, account_id: str) -> str:
        return f"{CLOUDFLARE_API_BASE}/accounts/{account_id}/ai/run/{self.model_id}"

    def _build_multipart_fields(
        self, request: FluxGenerationRequest
    ) -> list[tuple[str, tuple[Optional[str], bytes | str, Optional[str]]]]:
        # Use httpx multipart tuples so httpx generates boundaries automatically.
        fields: list[tuple[str, tuple[Optional[str], bytes | str, Optional[str]]]] = [
            ("prompt", (None, request.prompt, None)),
            ("width", (None, str(request.width), None)),
            ("height", (None, str(request.height), None)),
        ]
        if request.seed is not None:
            fields.append(("seed", (None, str(request.seed), None)))
        if request.guidance is not None:
            fields.append(("guidance", (None, str(request.guidance), None)))

        for idx, ref_path in enumerate(request.reference_image_paths):
            if not ref_path.is_file():
                raise FileNotFoundError(f"Reference image not found: {ref_path}")
            field_name = "input_image" if idx == 0 and len(request.reference_image_paths) == 1 else f"input_image_{idx}"
            ext = ref_path.suffix.lower()
            mime = "image/png" if ext == ".png" else "image/jpeg"
            fields.append((field_name, (ref_path.name, ref_path.read_bytes(), mime)))

        return fields

    def generate(self, request: FluxGenerationRequest) -> FluxGenerationResult:
        account_id, api_token = self._resolve_credentials()
        url = self.endpoint_url(account_id)
        files = self._build_multipart_fields(request)
        headers = {"Authorization": f"Bearer {api_token}"}

        client = self._http_client or httpx.Client(timeout=self.timeout_seconds)
        should_close = self._http_client is None

        try:
            response = client.post(url, headers=headers, files=files, timeout=self.timeout_seconds)
        except httpx.TimeoutException as exc:
            raise CloudflareTimeoutError(
                f"Cloudflare Workers AI request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise CloudflareProviderError(
                f"Cloudflare Workers AI HTTP transport error: {type(exc).__name__}"
            ) from exc
        finally:
            if should_close:
                client.close()

        if response.status_code in (401, 403):
            raise CloudflareAuthError(
                f"Cloudflare authentication/permission failed (HTTP {response.status_code}). "
                "Verify CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN permissions."
            )

        if _is_quota_or_billing_error(response.status_code, response.text):
            raise CloudflareQuotaError(
                f"Cloudflare free-tier quota exhausted or billing required (HTTP {response.status_code}). "
                "Do not retry automatically."
            )

        if response.status_code != 200:
            raise CloudflareResponseError(
                f"Cloudflare Workers AI returned HTTP {response.status_code}: {response.text[:300]}"
            )

        content_type = response.headers.get("content-type", "").lower()
        if content_type.startswith("image/"):
            raw_bytes = response.content
        else:
            try:
                payload = response.json()
            except ValueError as exc:
                raise CloudflareResponseError(
                    "Cloudflare response was neither an image nor valid JSON."
                ) from exc

            if not isinstance(payload, dict) or not payload.get("success", False):
                errors = payload.get("errors") if isinstance(payload, dict) else None
                raise CloudflareResponseError(
                    f"Cloudflare Workers AI reported failure: {errors or 'unknown error'}"
                )

            result_obj = payload.get("result")
            if not isinstance(result_obj, dict) or not isinstance(result_obj.get("image"), str):
                raise CloudflareResponseError(
                    "Cloudflare JSON response missing 'result.image' base64 string."
                )

            try:
                raw_bytes = base64.b64decode(result_obj["image"], validate=True)
            except Exception as exc:
                raise CloudflareResponseError(
                    f"Failed to decode base64 image from Cloudflare response: {exc}"
                ) from exc

        actual_w, actual_h, fmt = _validate_image_bytes(raw_bytes)
        return FluxGenerationResult(
            image_bytes=raw_bytes,
            image_format=fmt,
            width=actual_w,
            height=actual_h,
            model_id=self.model_id,
            prompt=request.prompt,
            seed=request.seed,
            guidance=request.guidance,
            generated_at=datetime.now(timezone.utc).isoformat(),
            provider=self.provider,
        )
