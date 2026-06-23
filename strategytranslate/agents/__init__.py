"""Multi-agent layer.

Each agent is a focused unit with a deterministic implementation that always
runs, plus an optional Google ADK ``LlmAgent`` definition used when a
``GOOGLE_API_KEY`` is configured. The :class:`~strategytranslate.agents.orchestrator.Orchestrator`
sequences them: Guardrail -> Translator -> Backtest -> Metrics -> Report.
"""
