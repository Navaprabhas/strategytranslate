"""Core domain logic for StrategyTranslate.

These modules contain the *real* implementations (data access, indicators,
backtesting, metrics, charting). The MCP server exposes them as tools and the
agents orchestrate them; there is a single source of truth for each capability.
"""
