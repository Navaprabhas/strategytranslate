"""Optional LLM helper (Google Gemini via the google-genai SDK).

All calls are best-effort: if the SDK is missing, no API key is set, or the call
fails for any reason, callers fall back to deterministic logic. This keeps the
whole system runnable offline while still leveraging an LLM when available.
"""
from __future__ import annotations

import json
import re

from ..config import get_settings


def llm_available() -> bool:
    if not get_settings().use_llm:
        return False
    try:
        import google.genai  # noqa: F401
    except Exception:
        return False
    return True


def complete(prompt: str, system: str | None = None) -> str | None:
    """Return the model's text response, or ``None`` on any failure."""
    settings = get_settings()
    if not settings.use_llm:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.google_api_key)
        config = None
        if system:
            config = types.GenerateContentConfig(system_instruction=system)
        resp = client.models.generate_content(
            model=settings.adk_model,
            contents=prompt,
            config=config,
        )
        return getattr(resp, "text", None)
    except Exception:
        return None


def complete_json(prompt: str, system: str | None = None) -> dict | None:
    """Call the model and parse a JSON object from the response."""
    text = complete(prompt, system=system)
    if not text:
        return None
    return _extract_json(text)


def _extract_json(text: str) -> dict | None:
    # Strip code fences if present.
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else text
    # Fall back to the first balanced-looking object.
    if not fenced:
        brace = re.search(r"\{.*\}", candidate, re.S)
        if brace:
            candidate = brace.group(0)
    try:
        return json.loads(candidate)
    except Exception:
        return None
