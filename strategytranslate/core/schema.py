"""Canonical data contracts shared across agents, tools and the API.

The :class:`StrategyRules` schema is the contract the Translator agent emits and
the Backtest agent consumes. Keeping it strict (via pydantic) means malformed
LLM output is rejected early instead of silently producing garbage trades.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class IndicatorKind(str, Enum):
    SMA = "SMA"
    EMA = "EMA"
    RSI = "RSI"
    MACD = "MACD"
    PRICE = "PRICE"
    VOLUME = "VOLUME"


class Operator(str, Enum):
    CROSSES_ABOVE = "crosses_above"
    CROSSES_BELOW = "crosses_below"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"


class Operand(BaseModel):
    """One side of a condition.

    ``kind`` selects the series; ``period``/``fast``/``slow``/``signal`` are used
    by indicators; ``value`` is used for plain numeric thresholds (kind omitted).
    """

    kind: IndicatorKind | None = None
    period: int | None = Field(default=None, ge=1, le=1000)
    fast: int | None = Field(default=None, ge=1, le=1000)
    slow: int | None = Field(default=None, ge=1, le=1000)
    signal: int | None = Field(default=None, ge=1, le=1000)
    value: float | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def _upper(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.upper()
        return v

    def label(self) -> str:
        if self.kind is None or self.kind == IndicatorKind.PRICE:
            if self.value is not None and self.kind is None:
                return f"{self.value:g}"
            return "PRICE"
        if self.kind == IndicatorKind.MACD:
            return f"MACD({self.fast or 12},{self.slow or 26},{self.signal or 9})"
        if self.kind == IndicatorKind.RSI:
            return f"RSI({self.period or 14})"
        if self.kind in (IndicatorKind.SMA, IndicatorKind.EMA):
            return f"{self.kind.value}({self.period or 20})"
        if self.kind == IndicatorKind.VOLUME:
            return f"VOLUME(avg {self.period or 20})" if self.period else "VOLUME"
        return self.kind.value


class Condition(BaseModel):
    left: Operand
    op: Operator
    right: Operand

    @field_validator("op", mode="before")
    @classmethod
    def _norm_op(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower().replace(" ", "_")
        return v

    def describe(self) -> str:
        readable = {
            Operator.CROSSES_ABOVE: "crosses above",
            Operator.CROSSES_BELOW: "crosses below",
            Operator.GREATER_THAN: ">",
            Operator.LESS_THAN: "<",
        }[self.op]
        return f"{self.left.label()} {readable} {self.right.label()}"


class IndicatorSpec(BaseModel):
    kind: IndicatorKind
    period: int | None = None
    fast: int | None = None
    slow: int | None = None
    signal: int | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def _upper(cls, v: Any) -> Any:
        return v.upper() if isinstance(v, str) else v


class StrategyRules(BaseModel):
    """Structured strategy emitted by the Translator agent."""

    entry_conditions: list[Condition] = Field(default_factory=list)
    exit_conditions: list[Condition] = Field(default_factory=list)
    indicators_required: list[IndicatorSpec] = Field(default_factory=list)
    # entry requires ALL conditions (and) or ANY (or)
    entry_logic: Literal["all", "any"] = "all"
    exit_logic: Literal["all", "any"] = "any"

    def is_empty(self) -> bool:
        return not self.entry_conditions and not self.exit_conditions


class ClarificationNeeded(BaseModel):
    """Returned by the Translator when the strategy is too ambiguous."""

    needs_clarification: Literal[True] = True
    question: str
    reason: str = ""
