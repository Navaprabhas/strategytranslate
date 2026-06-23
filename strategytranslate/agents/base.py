"""Shared agent primitives."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    """Uniform result envelope returned by every agent."""

    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    agent: str = ""

    @classmethod
    def success(cls, agent: str, **data: Any) -> "AgentResult":
        return cls(ok=True, data=dict(data), agent=agent)

    @classmethod
    def failure(cls, agent: str, error: str) -> "AgentResult":
        return cls(ok=False, error=error, agent=agent)
