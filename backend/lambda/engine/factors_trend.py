"""Trend factors from adjusted closes. Index t is the screen date."""

from __future__ import annotations

import math


def _closes(snapshot: dict) -> list[float | None]:
    raw = snapshot.get("closes")
    if not isinstance(raw, list):
        return []
    series: list[float | None] = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            series.append(None)
        else:
            series.append(float(value))
    return series


def momentum_12_1(snapshot: dict, _params: dict) -> float | None:
    """close[t-21] / close[t-252] - 1. ``closes`` ends at t."""
    closes = _closes(snapshot)
    if len(closes) < 253:
        return None
    recent = closes[-22]
    past = closes[-253]
    if recent is None or past is None or past == 0:
        return None
    return recent / past - 1


def above_sma200(snapshot: dict, _params: dict) -> float | None:
    """close[t] / mean(close[t-199..t]) - 1."""
    window = _closes(snapshot)[-200:]
    if len(window) < 200 or any(value is None for value in window):
        return None
    numbers = [float(value) for value in window if value is not None]
    mean = sum(numbers) / len(numbers)
    if mean == 0:
        return None
    return numbers[-1] / mean - 1


def volatility_252(snapshot: dict, _params: dict) -> float | None:
    """Annualised standard deviation of 252 daily log returns."""
    window = _closes(snapshot)[-253:]
    if len(window) < 253 or any(value is None or value <= 0 for value in window):
        return None
    numbers = [float(value) for value in window if value is not None]
    logs = [math.log(numbers[index] / numbers[index - 1]) for index in range(1, len(numbers))]
    mean = sum(logs) / len(logs)
    variance = sum((value - mean) ** 2 for value in logs) / len(logs)
    return math.sqrt(variance) * math.sqrt(252)


def beta_252(snapshot: dict, _params: dict) -> float | None:
    """Covariance of the stock and SPY over the variance of SPY, on 252 daily log returns.

    A missing close drops that day from both series. The previous close is
    not carried forward. Fewer than 252 aligned returns, or a flat
    benchmark, is None.
    """
    stock_raw = snapshot.get("betaCloses")
    if not isinstance(stock_raw, list):
        stock_raw = snapshot.get("closes")
    stock = _closes({"closes": stock_raw})
    benchmark = _closes({"closes": snapshot.get("benchmarkCloses")})
    count = min(len(stock), len(benchmark))
    stock = stock[-count:]
    benchmark = benchmark[-count:]
    paired: list[tuple[float, float]] = []
    for index in range(1, count):
        left, right = stock[index - 1], stock[index]
        base, next_base = benchmark[index - 1], benchmark[index]
        if None in (left, right, base, next_base):
            continue
        assert left is not None and right is not None and base is not None and next_base is not None  # nosec B101
        if min(left, right, base, next_base) <= 0:
            continue
        paired.append((math.log(right / left), math.log(next_base / base)))
    paired = paired[-252:]
    if len(paired) < 252:
        return None
    mean_stock = sum(item[0] for item in paired) / len(paired)
    mean_benchmark = sum(item[1] for item in paired) / len(paired)
    variance = sum((item[1] - mean_benchmark) ** 2 for item in paired) / len(paired)
    if variance == 0:
        return None
    covariance = sum((item[0] - mean_stock) * (item[1] - mean_benchmark) for item in paired) / len(paired)
    return covariance / variance
