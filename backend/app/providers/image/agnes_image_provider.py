from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import io
from pathlib import Path
from typing import Any, Optional

import httpx
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from app.core.config import get_settings


DEFAULT_AGNES_MODEL = "agnes-image-2.5-flash"
AGNES_IMAGES_ENDPOINT = "https://apihub.agnes-ai.com/v1/images/generations"


class AgnesProviderError(RuntimeError):
    """Base error for Agnes Image generation/editing failures."""


class AgnesConfigError(AgnesProviderError):
    """Raised when AGNES_API_KEY is missing."""


class AgnesAuthError(AgnesProviderError):
    """Raised on HTTP 401/403 authentication or permission failures."""


class AgnesTimeoutError(AgnesProviderError):
    """Raised when the Agnes API request times out."""


class AgnesResponseError(AgnesProviderError):
    """Raised when Agnes returns an invalid payload or corrupt image."""


class AgnesEditRequest(BaseModel):
    """Parameters for Agnes Image 2.5 Flash image-to-image editing."""

    prompt: str = Field(min_length=1)
    image_path: Path
    resolution: str = "1K"
    aspect_ratio: str = "4:3"
    response_format: str = "b64_json"


@dataclass(frozen=True)
class AgnesEditResult:
    """Validated edited image bytes and non-sensitive response metadata."""

    image_bytes: bytes
    image_format: str
    width: int
    height: int
    model_id: str
    prompt: str
    input_filename: str
    generated_at: str
    response_metadata: dict[str, Any]
    provider: str = "agnes_ai"


def _encode_image_data_uri(image_path: Path) -> str:
    if not image_path.is_file():
        raise FileNotFoundError(f"Input image not found: {image_path}")
    ext = image_path.suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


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
        raise AgnesResponseError(
            f"Agnes API returned invalid or corrupt image data: {exc}"
        ) from exc


def _redact_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED]")


class AgnesImageProvider:
    """Agnes Image 2.5 Flash image-to-image client."""

    provider = "agnes_ai"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_id: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        endpoint_url: str = AGNES_IMAGES_ENDPOINT,
        http_client: Optional[httpx.Client] = None,
    ):
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.agnes_api_key
        self.model_id = (model_id or settings.agnes_image_model or DEFAULT_AGNES_MODEL).strip()
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.agnes_timeout_seconds
        )
        self.endpoint_url = endpoint_url
        self._http_client = http_client

    def _resolve_api_key(self) -> str:
        key = (self._api_key or "").strip()
        if not key:
            raise AgnesConfigError(
                "Missing Agnes API key. Set AGNES_API_KEY in backend/.env or environment."
            )
        return key

    def build_payload(self, request: AgnesEditRequest) -> dict[str, Any]:
        data_uri = _encode_image_data_uri(request.image_path)
        return {
            "model": self.model_id,
            "prompt": request.prompt,
            "extra_body": {
                "image": data_uri,
                "response_format": request.response_format,
                "resolution": request.resolution,
                "aspect_ratio": request.aspect_ratio,
            },
        }

    def edit_image(self, request: AgnesEditRequest) -> AgnesEditResult:
        api_key = self._resolve_api_key()
        payload = self.build_payload(request)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        client = self._http_client or httpx.Client(timeout=self.timeout_seconds)
        should_close = self._http_client is None

        try:
            response = client.post(
                self.endpoint_url,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise AgnesTimeoutError(
                f"Agnes API request timed out after {self.timeout_seconds}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise AgnesProviderError(
                f"Agnes API HTTP transport error: {type(exc).__name__}"
            ) from exc
        finally:
            if should_close:
                client.close()

        if response.status_code in (401, 403):
            raise AgnesAuthError(
                f"Agnes authentication/permission failed (HTTP {response.status_code}). "
                "Verify AGNES_API_KEY."
            )

        if response.status_code != 200:
            safe_body = _redact_secret(response.text[:300], api_key)
            raise AgnesResponseError(
                f"Agnes API returned HTTP {response.status_code}: {safe_body}"
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise AgnesResponseError("Agnes API response was not valid JSON.") from exc

        if not isinstance(body, dict):
            raise AgnesResponseError("Agnes API response JSON must be an object.")

        b64_str: Optional[str] = None
        data_list = body.get("data")
        if isinstance(data_list, list) and data_list and isinstance(data_list[0], dict):
            raw_b64 = data_list[0].get("b64_json") or data_list[0].get("image")
            if isinstance(raw_b64, str):
                b64_str = raw_b64
        elif isinstance(body.get("image"), str):
            b64_str = body["image"]

        if not b64_str:
            raise AgnesResponseError(
                "Agnes API JSON response missing Base64 image ('data[0].b64_json')."
            )

        if "," in b64_str and b64_str.lstrip().startswith("data:image/"):
            b64_str = b64_str.split(",", 1)[1]

        try:
            raw_bytes = base64.b64decode(b64_str, validate=True)
        except Exception as exc:
            raise AgnesResponseError(
                f"Failed to decode Base64 image from Agnes API response: {exc}"
            ) from exc

        width, height, fmt = _validate_image_bytes(raw_bytes)

        # Strip raw base64 image from stored response_metadata
        meta: dict[str, Any] = {
            k: v for k, v in body.items() if k not in ("data", "image")
        }
        if isinstance(data_list, list) and data_list and isinstance(data_list[0], dict):
            meta["item_keys"] = sorted(data_list[0].keys())

        return AgnesEditResult(
            image_bytes=raw_bytes,
            image_format=fmt,
            width=width,
            height=height,
            model_id=self.model_id,
            prompt=request.prompt,
            input_filename=request.image_path.name,
            generated_at=datetime.now(timezone.utc).isoformat(),
            response_metadata=meta,
            provider=self.provider,
        )
