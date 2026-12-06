from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from app.providers.vision.base import (
    VisionPrediction,
    build_benchmark_question_prompt,
    inspect_image_for_vlm,
    redact_secret,
)


MAX_RETRY_AFTER_SECONDS = 5.0


def classify_http_error(status_code: int, raw_body: str, api_key: str, provider_label: str) -> tuple[str, str]:
    safe_body = redact_secret(raw_body[:350], api_key)
    lower = safe_body.lower()
    if status_code == 401:
        return "auth_error", f"{provider_label} rejected API key (HTTP 401): {safe_body}"
    if status_code == 403:
        return "permission_denied", f"{provider_label} permission denied (HTTP 403): {safe_body}"
    if status_code == 404:
        return "model_not_found", f"{provider_label} model not found or unavailable (HTTP 404): {safe_body}"
    if status_code == 413:
        return "payload_too_large", f"{provider_label} image payload too large (HTTP 413)."
    if status_code == 429:
        upstream_provider = None
        try:
            parsed = json.loads(raw_body)
            meta = parsed.get("error", {}).get("metadata", {}) if isinstance(parsed, dict) else {}
            if isinstance(meta, dict) and meta.get("provider_name"):
                upstream_provider = str(meta["provider_name"])
        except ValueError:
            pass
        if upstream_provider or "temporarily rate-limited upstream" in lower:
            src = f"upstream ({upstream_provider})" if upstream_provider else "upstream provider"
            return "upstream_rate_limit", f"{provider_label} {src} rate-limited (HTTP 429): {safe_body}"
        if "quota" in lower or "credit" in lower or "billing" in lower:
            return "quota_exhausted", f"{provider_label} free-tier quota exhausted (HTTP 429): {safe_body}"
        return "rate_limit", f"{provider_label} account rate limit exceeded (HTTP 429): {safe_body}"
    if status_code == 400 and ("image" in lower or "vision" in lower or "modality" in lower):
        return "unsupported_image", f"{provider_label} rejected image input (HTTP 400): {safe_body}"
    if status_code in (502, 503, 504):
        return "provider_unavailable", f"{provider_label} temporarily unavailable (HTTP {status_code})."
    return "provider_error", f"{provider_label} returned HTTP {status_code}: {safe_body}"


def _parse_retry_after(response: httpx.Response) -> Optional[float]:
    raw = response.headers.get("Retry-After")
    if not raw:
        return None
    try:
        val = float(raw.strip())
        return max(0.0, val)
    except ValueError:
        return None


def call_openai_compat_vision(
    *,
    endpoint_url: str,
    api_key: str,
    model_id: str,
    provider_label: str,
    image_path: Path,
    question: str,
    answer_type: Optional[str] = None,
    timeout_seconds: float = 60.0,
    extra_headers: Optional[dict[str, str]] = None,
    reasoning_config: Optional[dict[str, Any]] = None,
    http_client: Optional[httpx.Client] = None,
    max_retries: int = 1,
) -> VisionPrediction:
    """Shared OpenAI-compatible multimodal chat completions caller."""
    try:
        _, _, data_uri, width, height = inspect_image_for_vlm(image_path)
    except FileNotFoundError as exc:
        return VisionPrediction(status="error", execution_ms=0, error=str(exc), error_code="image_not_found")
    except ValueError as exc:
        return VisionPrediction(status="error", execution_ms=0, error=str(exc), error_code="invalid_image")

    dims = [width, height]
    payload: dict[str, Any] = {
        "model": model_id,
        "temperature": 0.0,
        "max_tokens": 1024,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": build_benchmark_question_prompt(question, answer_type=answer_type)},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        ],
    }
    if reasoning_config is not None:
        payload["reasoning"] = reasoning_config
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        **(extra_headers or {}),
    }

    t0 = time.perf_counter()
    client = http_client or httpx.Client(timeout=timeout_seconds)
    should_close = http_client is None
    response: Optional[httpx.Response] = None

    try:
        for attempt in range(max_retries + 1):
            try:
                response = client.post(endpoint_url, headers=headers, json=payload, timeout=timeout_seconds)
            except httpx.TimeoutException as exc:
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                return VisionPrediction(
                    status="error",
                    execution_ms=elapsed_ms,
                    error=f"{provider_label} request timed out after {timeout_seconds}s ({type(exc).__name__}).",
                    error_code="timeout",
                    reasoning_config=reasoning_config,
                    original_dimensions=dims,
                    effective_dimensions=dims,
                    image_transformation="none",
                )
            except (httpx.RemoteProtocolError, httpx.ConnectError) as exc:
                if attempt < max_retries:
                    time.sleep(0.5)
                    continue
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                cause_name = type(exc.__cause__).__name__ if exc.__cause__ else None
                headers_received = hasattr(exc, "response") and getattr(exc, "response", None) is not None
                err_code = (
                    "transport_protocol_error"
                    if isinstance(exc, httpx.RemoteProtocolError)
                    else "connection_error"
                )
                detail = (
                    f"{provider_label} transport failure ({type(exc).__name__}"
                    f"{f', cause={cause_name}' if cause_name else ''}, "
                    f"headers_received={headers_received}, timeout={timeout_seconds}s)"
                )
                return VisionPrediction(
                    status="error",
                    execution_ms=elapsed_ms,
                    error=redact_secret(detail, api_key),
                    error_code=err_code,
                    reasoning_config=reasoning_config,
                    original_dimensions=dims,
                    effective_dimensions=dims,
                    image_transformation="none",
                )
            except httpx.HTTPError as exc:
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                return VisionPrediction(
                    status="error",
                    execution_ms=elapsed_ms,
                    error=redact_secret(f"{provider_label} transport error: {type(exc).__name__}", api_key),
                    error_code="provider_unavailable",
                    reasoning_config=reasoning_config,
                    original_dimensions=dims,
                    effective_dimensions=dims,
                    image_transformation="none",
                )

            if response.status_code == 429 and attempt < max_retries:
                retry_after = _parse_retry_after(response)
                # Conservative bounded retry only when Retry-After is absent or <= 5s
                if retry_after is None or retry_after <= MAX_RETRY_AFTER_SECONDS:
                    time.sleep(min(retry_after if retry_after is not None else 1.0, MAX_RETRY_AFTER_SECONDS))
                    continue
            break
    finally:
        if should_close:
            client.close()

    assert response is not None
    elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))

    if response.status_code != 200:
        err_code, err_msg = classify_http_error(response.status_code, response.text, api_key, provider_label)
        return VisionPrediction(
            status="error",
            execution_ms=elapsed_ms,
            error=err_msg,
            error_code=err_code,
            original_dimensions=dims,
            effective_dimensions=dims,
            image_transformation="none",
        )

    try:
        body = response.json()
        choice = body["choices"][0]
        message = choice["message"]
        raw_content = message.get("content")
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        return VisionPrediction(
            status="error",
            execution_ms=elapsed_ms,
            error=f"{provider_label} returned invalid response format: {exc}",
            error_code="invalid_response",
            original_dimensions=dims,
            effective_dimensions=dims,
            image_transformation="none",
        )

    if isinstance(raw_content, list):
        text = " ".join(
            str(part.get("text", "")) for part in raw_content if isinstance(part, dict)
        ).strip()
    else:
        text = str(raw_content or "").strip()

    finish_reason = choice.get("finish_reason")
    reasoning_text = message.get("reasoning") or message.get("reasoning_content")
    refusal_text = message.get("refusal")

    if not text:
        diag_parts = []
        if finish_reason:
            diag_parts.append(f"finish_reason={finish_reason}")
        if refusal_text:
            diag_parts.append(f"refusal={str(refusal_text)[:120]}")
        if reasoning_text:
            diag_parts.append("reasoning tokens emitted without final content")
        diag = f" ({'; '.join(diag_parts)})" if diag_parts else ""
        return VisionPrediction(
            status="error",
            execution_ms=elapsed_ms,
            error=f"{provider_label} returned an empty content response{diag}.",
            error_code="invalid_response",
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            reasoning_config=reasoning_config,
            original_dimensions=dims,
            effective_dimensions=dims,
            image_transformation="none",
        )

    raw_usage = body.get("usage")
    token_usage: Optional[dict[str, int]] = None
    if isinstance(raw_usage, dict):
        token_usage = {
            k: int(v)
            for k, v in raw_usage.items()
            if k in ("prompt_tokens", "completion_tokens", "total_tokens") and isinstance(v, (int, float))
        } or None

    actual_model = body.get("model") if isinstance(body.get("model"), str) else model_id

    return VisionPrediction(
        status="ok",
        response=text,
        execution_ms=elapsed_ms,
        actual_model_id=actual_model,
        token_usage=token_usage,
        finish_reason=str(finish_reason) if finish_reason is not None else None,
        reasoning_config=reasoning_config,
        original_dimensions=dims,
        effective_dimensions=dims,
        image_transformation="none",
    )
