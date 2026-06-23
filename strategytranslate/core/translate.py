"""Deterministic natural-language -> StrategyRules translator.

This is a rule-based parser used as the default (no-API-key) translation engine
and as a robust fallback/validator behind the LLM-backed Translator agent. It
recognises moving-average crossovers, RSI/MACD thresholds, price crossovers and
volume conditions. When it cannot extract any condition it asks for
clarification rather than guessing.
"""
from __future__ import annotations

import re

from .schema import (
    ClarificationNeeded,
    Condition,
    IndicatorKind,
    IndicatorSpec,
    Operand,
    Operator,
    StrategyRules,
)

_BUY_WORDS = ("buy", "enter", "go long", "open position", "long when")
_SELL_WORDS = ("sell", "exit", "close position", "take profit", "stop")


def _split_clauses(text: str) -> tuple[list[str], list[str]]:
    """Split text into entry/exit clause groups by buy/sell keywords."""
    # Normalise sentence delimiters.
    parts = re.split(r"(?<=[.;\n])|(?=\b(?:buy|sell|enter|exit)\b)", text, flags=re.I)
    parts = [p.strip() for p in parts if p and p.strip()]
    entry, exit_ = [], []
    for p in parts:
        low = p.lower()
        if any(w in low for w in _SELL_WORDS):
            exit_.append(p)
        elif any(w in low for w in _BUY_WORDS):
            entry.append(p)
    return entry, exit_


def _ma_operand(clause: str, match: re.Match) -> Operand:
    period = int(match.group("period"))
    kind = IndicatorKind.EMA if "ema" in match.group(0).lower() or "exponential" in clause.lower() else IndicatorKind.SMA
    return Operand(kind=kind, period=period)


_MA_RE = re.compile(
    r"(?P<period>\d{1,4})[\s-]*(?:day|d|period)?[\s-]*"
    r"(?:exponential\s+)?(?:moving\s+average|ma|sma|ema)",
    re.I,
)


def _extract_ma_crossover(clause: str) -> Condition | None:
    mas = list(_MA_RE.finditer(clause))
    if len(mas) < 2:
        return None
    low = clause.lower()
    if "above" in low or "over" in low or "golden" in low:
        op = Operator.CROSSES_ABOVE
    elif "below" in low or "under" in low or "death" in low:
        op = Operator.CROSSES_BELOW
    else:
        op = Operator.CROSSES_ABOVE
    left = _ma_operand(clause, mas[0])
    right = _ma_operand(clause, mas[1])
    return Condition(left=left, op=op, right=right)


_RSI_RE = re.compile(r"rsi[^0-9]{0,20}(?P<val>\d{1,3}(?:\.\d+)?)", re.I)


def _extract_rsi(clause: str) -> Condition | None:
    m = _RSI_RE.search(clause)
    if not m:
        return None
    val = float(m.group("val"))
    low = clause.lower()
    if "above" in low or "over" in low or "greater" in low or ">" in low:
        op = Operator.GREATER_THAN
    elif "below" in low or "under" in low or "less" in low or "<" in low:
        op = Operator.LESS_THAN
    else:
        op = Operator.GREATER_THAN
    return Condition(
        left=Operand(kind=IndicatorKind.RSI, period=14),
        op=op,
        right=Operand(value=val),
    )


def _extract_macd(clause: str) -> Condition | None:
    low = clause.lower()
    if "macd" not in low:
        return None
    if "above" in low or "bullish" in low or "cross up" in low:
        op = Operator.CROSSES_ABOVE
    elif "below" in low or "bearish" in low or "cross down" in low:
        op = Operator.CROSSES_BELOW
    else:
        op = Operator.CROSSES_ABOVE
    # MACD vs its signal line (both sides MACD -> engine resolves signal line).
    return Condition(
        left=Operand(kind=IndicatorKind.MACD, fast=12, slow=26, signal=9),
        op=op,
        right=Operand(kind=IndicatorKind.MACD, fast=12, slow=26, signal=9),
    )


_PRICE_MA_RE = re.compile(
    r"price\s+(?P<dir>crosses?\s+above|crosses?\s+below|above|below)\s+"
    r"(?:the\s+)?(?P<period>\d{1,4})[\s-]*(?:day|d)?[\s-]*"
    r"(?:moving\s+average|ma|sma|ema)",
    re.I,
)


def _extract_price_ma(clause: str) -> Condition | None:
    m = _PRICE_MA_RE.search(clause)
    if not m:
        return None
    direction = m.group("dir").lower()
    period = int(m.group("period"))
    kind = IndicatorKind.EMA if "ema" in clause.lower() else IndicatorKind.SMA
    if "above" in direction:
        op = Operator.CROSSES_ABOVE if "cross" in direction else Operator.GREATER_THAN
    else:
        op = Operator.CROSSES_BELOW if "cross" in direction else Operator.LESS_THAN
    return Condition(
        left=Operand(kind=IndicatorKind.PRICE),
        op=op,
        right=Operand(kind=kind, period=period),
    )


_VOL_RE = re.compile(
    r"volume\s+(?P<dir>above|below|greater than|less than|>|<)\s+"
    r"(?:its\s+|the\s+)?(?:(?P<period>\d{1,4})[\s-]*day\s+)?average",
    re.I,
)


def _extract_volume(clause: str) -> Condition | None:
    m = _VOL_RE.search(clause)
    if not m:
        return None
    direction = m.group("dir").lower()
    period = int(m.group("period")) if m.group("period") else 20
    op = Operator.GREATER_THAN if direction in ("above", "greater than", ">") else Operator.LESS_THAN
    return Condition(
        left=Operand(kind=IndicatorKind.VOLUME),
        op=op,
        right=Operand(kind=IndicatorKind.VOLUME, period=period),
    )


_EXTRACTORS = (
    _extract_ma_crossover,
    _extract_price_ma,
    _extract_rsi,
    _extract_macd,
    _extract_volume,
)


def _conditions_for(clause: str) -> list[Condition]:
    found: list[Condition] = []
    for fn in _EXTRACTORS:
        c = fn(clause)
        if c is not None:
            found.append(c)
    return found


def _collect_indicators(conditions: list[Condition]) -> list[IndicatorSpec]:
    specs: dict[str, IndicatorSpec] = {}
    for cond in conditions:
        for operand in (cond.left, cond.right):
            if operand.kind in (None, IndicatorKind.PRICE):
                continue
            spec = IndicatorSpec(
                kind=operand.kind,
                period=operand.period,
                fast=operand.fast,
                slow=operand.slow,
                signal=operand.signal,
            )
            specs[spec.model_dump_json()] = spec
    return list(specs.values())


def translate(text: str) -> StrategyRules | ClarificationNeeded:
    """Translate plain-English ``text`` into structured rules (or a clarification)."""
    text = (text or "").strip()
    if not text:
        return ClarificationNeeded(
            question="What strategy would you like to backtest?",
            reason="Empty strategy description.",
        )

    entry_clauses, exit_clauses = _split_clauses(text)
    # If no explicit buy/sell split, treat the whole text as a single entry rule
    # and infer exits from any remaining signal language.
    if not entry_clauses and not exit_clauses:
        entry_clauses = [text]

    entry_conditions: list[Condition] = []
    for clause in entry_clauses:
        entry_conditions.extend(_conditions_for(clause))

    exit_conditions: list[Condition] = []
    for clause in exit_clauses:
        exit_conditions.extend(_conditions_for(clause))

    if not entry_conditions and not exit_conditions:
        return ClarificationNeeded(
            question=(
                "I couldn't identify concrete entry/exit signals. Try naming "
                "indicators and thresholds, e.g. 'Buy when the 50-day SMA crosses "
                "above the 200-day SMA; sell when RSI rises above 70.'"
            ),
            reason="No recognisable indicator conditions were found.",
        )

    rules = StrategyRules(
        entry_conditions=entry_conditions,
        exit_conditions=exit_conditions,
        indicators_required=_collect_indicators(entry_conditions + exit_conditions),
        entry_logic="all",
        exit_logic="any",
    )
    return rules
