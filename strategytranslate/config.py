"""Centralised configuration loaded from environment variables.

All settings have safe defaults so the application runs out-of-the-box without
a ``.env`` file. Secrets (e.g. ``GOOGLE_API_KEY``) are read from the environment
only and are never hardcoded.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

try:  # optional, only to populate os.environ from a local .env during dev
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv is optional
    pass


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Google ADK / Gemini
    google_api_key: str = field(default_factory=lambda: os.getenv("GOOGLE_API_KEY", "").strip())
    adk_model: str = field(default_factory=lambda: os.getenv("ADK_MODEL", "gemini-2.0-flash"))

    # MCP
    mcp_transport: str = field(default_factory=lambda: os.getenv("MCP_TRANSPORT", "stdio"))
    mcp_host: str = field(default_factory=lambda: os.getenv("MCP_HOST", "127.0.0.1"))
    mcp_port: int = field(default_factory=lambda: int(os.getenv("MCP_PORT", "8765")))

    # API
    api_host: str = field(default_factory=lambda: os.getenv("API_HOST", "0.0.0.0"))
    api_port: int = field(default_factory=lambda: int(os.getenv("API_PORT", "8000")))
    api_cors_origins: str = field(default_factory=lambda: os.getenv("API_CORS_ORIGINS", "*"))
    api_rate_limit: str = field(default_factory=lambda: os.getenv("API_RATE_LIMIT", "30/minute"))

    # Data
    default_lookback_days: int = field(
        default_factory=lambda: int(os.getenv("DEFAULT_LOOKBACK_DAYS", "730"))
    )
    allow_synthetic_data: bool = field(
        default_factory=lambda: _as_bool(os.getenv("ALLOW_SYNTHETIC_DATA"), True)
    )

    @property
    def use_llm(self) -> bool:
        """Whether real LLM-backed ADK agents should be used."""
        return bool(self.google_api_key)

    @property
    def cors_origin_list(self) -> list[str]:
        raw = self.api_cors_origins.strip()
        if raw in ("", "*"):
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
