from __future__ import annotations

from typing import Optional

from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.nlp_scene import NLPSceneSpecification


class NLPParserError(RuntimeError):
    """Raised when the configured NLP provider cannot parse a scene description."""


class NLPConfigError(NLPParserError):
    """Raised when GEMINI_API_KEY or google-genai is unavailable."""


SYSTEM_INSTRUCTION = """You are a precise flood-rescue scene parser for an aerial visual benchmark.
Convert the user's natural-language description into a structured JSON specification.

Rules:
1. Extract ONLY entities explicitly mentioned (human, animal, rescue_vessel, rescue_vehicle).
   - Do NOT invent a rescue boat or any other entity if not mentioned.
   - Preserve exact quantities (e.g., "two people" -> quantity=2; or separate instances if they have distinct occlusion/locations like person_1 and person_2).
2. Extract spatial relationships using ONLY: beside, near, behind, on_top_of, inside, partially_hidden_by, approaching, moving_away_from.
3. Extract environment details (setting: rural/urban/mixed/unknown, landscape_features, floodwater_appearance, weather, vegetation_present, debris_present, camera_perspective).
4. Set division to "normal", "moderate", or "difficult" based on the description (default "normal" if unspecified).
5. Flag any conflicting instructions in `conflicts` and any missing or ambiguous details (e.g. unspecified weather or camera angle) in `ambiguities`. Never silently invent unstated details.
6. Set parser_provider="google_gemini" and parser_model to the model name used."""


class GeminiNLPSceneParser:
    """Structured-output NLP scene parser backed by Google Gemini."""

    provider = "google_gemini"

    def __init__(
        self,
        model_id: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        settings = get_settings()
        self.model_id = model_id or settings.aerovana_gemini_nlp_model
        self._api_key = api_key if api_key is not None else settings.gemini_api_key

    def parse(
        self,
        description: str,
        division_override: Optional[str] = None,
    ) -> NLPSceneSpecification:
        key = (self._api_key or "").strip()
        if not key:
            raise NLPConfigError(
                "GEMINI_API_KEY is not configured. Cannot run structured NLP scene parsing."
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise NLPConfigError("google-genai SDK is not installed.") from exc

        client = genai.Client(api_key=key)
        prompt = (
            f"Parse this aerial flood-rescue scene description into structured JSON.\n"
            f"Description: {description.strip()}"
        )
        active_model = self.model_id
        try:
            response = client.models.generate_content(
                model=active_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=NLPSceneSpecification,
                    temperature=0.1,
                ),
            )
        except Exception as exc:
            if "404" in str(exc) and active_model == "gemini-2.5-flash":
                active_model = "gemini-3.5-flash-lite"
                try:
                    response = client.models.generate_content(
                        model=active_model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_INSTRUCTION,
                            response_mime_type="application/json",
                            response_schema=NLPSceneSpecification,
                            temperature=0.1,
                        ),
                    )
                except Exception as retry_exc:
                    raise NLPParserError(
                        f"Gemini NLP parsing failed: {type(retry_exc).__name__}: {retry_exc}"
                    ) from retry_exc
            else:
                raise NLPParserError(f"Gemini NLP parsing failed: {type(exc).__name__}: {exc}") from exc

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise NLPParserError("Gemini returned an empty response for NLP scene parsing.")

        try:
            spec = NLPSceneSpecification.model_validate_json(raw_text)
        except ValidationError as exc:
            raise NLPParserError(f"Gemini output failed Pydantic validation: {exc}") from exc

        spec.raw_description = description.strip()
        spec.parser_provider = self.provider
        spec.parser_model = active_model
        if division_override in ("normal", "moderate", "difficult"):
            spec.division = division_override  # type: ignore[assignment]
        return spec
