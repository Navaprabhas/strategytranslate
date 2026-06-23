"""ADK entry module.

The Google ADK tooling (``adk run`` / ``adk web``) discovers a module-level
``root_agent``. It is built lazily so importing this package never requires the
ADK SDK to be installed (the CLI/API use the deterministic Orchestrator).

Example:
    adk web            # then select "strategytranslate"
    adk run strategytranslate
"""
from __future__ import annotations

from .agents.orchestrator import build_root_agent


def __getattr__(name: str):  # pragma: no cover - exercised only under ADK runtime
    if name == "root_agent":
        return build_root_agent()
    raise AttributeError(name)
