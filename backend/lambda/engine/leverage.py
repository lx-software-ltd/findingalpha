"""Leverage level. Nothing here may return a level above the hard cap."""

from __future__ import annotations

import math
from typing import Any

from limits import HARD_LEVERAGE_CAP

_SESSIONS = 252


def market_state(spy_adjusted_closes: list[float]) -> dict[str, float] | None:
    """Last close, moving averages, and 20-session annualised volatility.

    A history shorter than 200 closes, or a non-positive price, is missing.
    """
    closes = [float(price) for price in spy_adjusted_closes]
    if len(closes) < 200 or any(price <= 0 or not math.isfinite(price) for price in closes[-200:]):
        return None
    returns = [math.log(closes[index] / closes[index - 1]) for index in range(-20, 0)]
    mean = sum(returns) / len(returns)
    variance = sum((item - mean) ** 2 for item in returns) / (len(returns) - 1)
    return {
        "last": closes[-1],
        "sma50": sum(closes[-50:]) / 50,
        "sma200": sum(closes[-200:]) / 200,
        "volatility20": math.sqrt(variance) * math.sqrt(_SESSIONS),
    }


def drawdown(snapshots: list[float]) -> float:
    """Fall of the latest equity from the highest value in the series."""
    if not snapshots:
        return 0.0
    peak = max(float(value) for value in snapshots)
    last = float(snapshots[-1])
    if peak <= 0:
        return 0.0
    return max(0.0, (peak - last) / peak)


def step_down_required(market: dict[str, float] | None, drawdown_value: float, register: dict[str, Any]) -> bool:
    """True when any step-down condition holds. A missing market steps down."""
    if market is None:
        return True
    rules = register["leverage"]["stepDown"]
    if drawdown_value >= float(rules["toOneAtPortfolioDrawdown"]):
        return True
    if market["last"] < market["sma200"]:
        return True
    return market["volatility20"] >= float(rules["toOneAtBenchmarkVolatility20"])


def step_up_allowed(market: dict[str, float] | None, drawdown_value: float, register: dict[str, Any]) -> bool:
    """True only when every step-up condition holds."""
    if market is None:
        return False
    rules = register["leverage"]["stepUp"]
    return (
        market["last"] > market["sma200"]
        and market["sma50"] > market["sma200"]
        and market["volatility20"] <= float(rules["maxBenchmarkVolatility20"])
        and drawdown_value <= float(rules["maxPortfolioDrawdown"])
    )


def target_level(
    current: float,
    market: dict[str, float] | None,
    drawdown_value: float,
    register: dict[str, Any],
    enabled: bool,
    is_rebalance: bool,
) -> float:
    """The leverage level after one decision. At most one notch, and never above the cap."""
    cap = min(float(register["leverage"]["hardCap"]), HARD_LEVERAGE_CAP)
    if not enabled or step_down_required(market, drawdown_value, register):
        return min(1.0, cap)
    level = float(current)
    if is_rebalance and step_up_allowed(market, drawdown_value, register):
        higher = [float(item) for item in register["leverage"]["levels"] if float(item) > level]
        if higher:
            level = min(higher)
    return min(level, cap)


def buys_halted(drawdown_value: float, register: dict[str, Any]) -> bool:
    """True at or beyond the halt drawdown."""
    return drawdown_value >= float(register["leverage"]["haltBuysAtPortfolioDrawdown"])


def margin_call_fall(level: float = HARD_LEVERAGE_CAP, maintenance: float = 0.30) -> float:
    """The position decline that uses up excess equity at ``maintenance``.

    At 1.5 times and a 30 percent maintenance requirement this is about 52 percent.
    """
    if level <= 1 or maintenance <= 0 or maintenance >= 1:
        return 0.0
    # Equity after a fall f: 1 - level*f. Required equity: maintenance * level * (1-f).
    return (1 - maintenance * level) / (level * (1 - maintenance))
