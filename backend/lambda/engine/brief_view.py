"""The brief's sections from records only. Weights and percentages, never dollar amounts."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

import ledger
import leverage
import orders

WATCHED_JOBS = (
    "ingest_daily",
    "reconcile",
    "daily_check",
    "execute_holds",
    "post_trade",
    "monthly_rebalance",
    "brief_compile",
)
_SWITCHES = ("ingestEnabled", "committeeEnabled", "tradingEnabled", "leverageEnabled", "briefEmailEnabled")


def build(records: Any, session: str, *, theses: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Planned, last session, portfolio, watch, and system sections for ``session``."""
    snaps = records.query_pk(ledger.PK, "SNAP#")
    equity = _number(snaps[-1].get("equity")) if snaps else None
    holds = records.query_pk(orders.PK, "HOLD#")
    return {
        "planned": _planned(records, holds, equity),
        "executed": _executed(records, holds, session),
        "portfolio": _portfolio(records, snaps),
        "watch": _watch(records, theses),
        "system": _system(records, snaps),
    }


def last_session(today: date | None = None, *, is_session: Callable[[date], bool] | None = None) -> str | None:
    """The New York session the morning brief reports on, or None after a day without one."""
    import market_calendar

    day = (today or market_calendar.new_york_today()) - timedelta(days=1)
    check = is_session or _is_session
    return day.isoformat() if check(day) else None


def _is_session(day: date) -> bool:
    try:
        import market_calendar

        return day in market_calendar.sessions(day, day, market_calendar.fetch_alpaca_year)
    except Exception:
        return day.weekday() < 5


def _planned(records: Any, holds: list[dict[str, Any]], equity: float | None) -> list[dict[str, Any]]:
    pending = sorted(
        (item for item in holds if item.get("status") == "pending"),
        key=lambda item: (str(item.get("executeAt") or ""), item.get("side") != "sell", str(item.get("symbol"))),
    )
    found = []
    for item in pending:
        order = records.get(orders.PK, f"ORDER#{item.get('orderId')}") or {}
        weight = ""
        quantity = _number(order.get("quantity"))
        price = _number(order.get("referencePrice"))
        if equity and quantity is not None and price is not None:
            weight = _percent(quantity * price / equity)
        found.append(
            {
                "holdId": str(item.get("holdId") or ""),
                "batchId": str(item.get("batchId") or ""),
                "symbol": str(item.get("symbol") or ""),
                "side": str(item.get("side") or ""),
                "reason": str(item.get("reason") or ""),
                "weight": weight,
                "executeAt": str(item.get("executeAt") or ""),
            }
        )
    return found


def _executed(records: Any, holds: list[dict[str, Any]], session: str) -> list[dict[str, Any]]:
    found = []
    for item in holds:
        if str(item.get("executeAt") or "")[:10] != session:
            continue
        order = records.get(orders.PK, f"ORDER#{item.get('orderId')}") or {}
        found.append(
            {
                "symbol": str(item.get("symbol") or ""),
                "side": str(item.get("side") or ""),
                "status": str(order.get("status") or item.get("status") or ""),
            }
        )
    return sorted(found, key=lambda item: (item["side"] != "sell", item["symbol"]))


def _portfolio(records: Any, snaps: list[dict[str, Any]]) -> dict[str, Any]:
    if not snaps:
        return {"status": "not open"}
    values = [value for value in (_number(snap.get("equity")) for snap in snaps) if value is not None]
    if not values:
        return {"status": "no valuation"}
    opening = [_number(item.get("amountUsd")) for item in ledger._of_type(records, "opening_balance")]
    start = next((value for value in opening if value), None) or values[0]
    last = values[-1]
    latest = snaps[-1]
    month = str(latest.get("date") or "")[:7]
    before = [_number(snap.get("equity")) for snap in snaps if str(snap.get("date") or "")[:7] < month]
    month_start = next((value for value in reversed(before) if value), None) or start
    benchmarks = latest.get("benchmarks") or {}
    return {
        "returnSinceStart": _percent(last / start - 1) if start else "",
        "returnThisMonth": _percent(last / month_start - 1) if month_start else "",
        "benchmark": str(benchmarks.get("spyNet") or "not measured yet"),
        "level": str(latest.get("level") or "1.0"),
        "gross": _percent(_number(latest.get("gross")) or 0.0),
        "drawdown": _percent(leverage.drawdown(values)),
        "positions": len(ledger.positions(records)),
    }


def _watch(records: Any, theses: list[dict[str, Any]] | None) -> list[str]:
    if theses is None:
        theses = _active_theses()
    if theses is None:
        return []
    active = {str(item.get("symbol")) for item in theses if item.get("status", "active") == "active"}
    return [
        f"{symbol} has no active thesis. The next rebalance sells it."
        for symbol in sorted(ledger.positions(records))
        if symbol not in active
    ]


def _system(records: Any, snaps: list[dict[str, Any]]) -> dict[str, Any]:
    import breakers

    failed = []
    for job in WATCHED_JOBS:
        runs = records.query_pk(f"JOB#{job}", "RUN#")
        if runs and runs[-1].get("status") == "failed":
            detail = str(runs[-1].get("errorMessage") or runs[-1].get("errorClass") or "failed")
            failed.append(f"{job} ({detail[:120]})")
    tripped = []
    for name in breakers.SCOPES:
        row = records.get(f"BREAKER#{name}", "STATE") or {}
        if row.get("tripped"):
            tripped.append(f"{name}: {row.get('reason') or ''}".rstrip(": "))
    return {
        "failedJobs": failed,
        "breakers": tripped,
        "switchesOff": _switches_off(),
        "paperDays": len(snaps),
        "modelSpend": _spend(),
    }


def _switches_off() -> list[str]:
    try:
        import kill_switch

        return [name for name in _SWITCHES if not kill_switch.is_enabled(name)]
    except Exception:
        return ["unreadable"]


def _spend() -> str:
    try:
        import llm_budget

        _day, month = llm_budget.spent()
        return f"{month:.2f} of {llm_budget.month_cap():.2f} US dollars this month"
    except Exception:
        return ""


def _active_theses() -> list[dict[str, Any]] | None:
    try:
        import store

        return [dict(row) for row in store.query_gsi1("THESIS_ACTIVE")]
    except Exception:
        return None


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _percent(value: float) -> str:
    return f"{value * 100:.2f}%"
