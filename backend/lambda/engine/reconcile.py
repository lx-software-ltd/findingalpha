"""Compare the ledger with the broker. A difference stops the job."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import ledger

_CASH_TOLERANCE = Decimal("1")


def run(
    broker: Any,
    records: Any,
    register: dict[str, Any],
    prices: dict[str, Any],
    *,
    dates: list[str],
    dividends: list[dict[str, Any]] | None = None,
    settlement_debits: dict[str, Any] | None = None,
    level: float = 1.0,
    rules_applied: bool = False,
    benchmarks: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Book what the broker reported, then compare quantities and cash."""
    since = _since(records)
    activities = broker.activities_since(since)
    ledger.book_fills(activities, records)
    debits = settlement_debits or {}
    for date in dates:
        ledger.book_dividends(
            date, ledger.positions_before(records, date), _dividends_on(dividends, date, dates), register, records
        )
        ledger.book_interest(date, debits.get(date, 0), register, records)
    differences = _differences(broker, records, prices)
    body = {
        "equity": str(ledger.equity(prices, records)),
        "cashReal": str(ledger.cash_real(records)),
        "gross": str(_gross(records, prices)),
        "level": level,
        "rulesApplied": bool(rules_applied),
        "benchmarks": benchmarks or {},
    }
    if dates:
        ledger.snapshot(dates[-1], records, body)
    if differences:
        _trip(differences, records, dates[-1] if dates else "")
        return {"ok": False, "status": "failed_mismatch", "differences": differences}
    return {"ok": True, "status": "succeeded", "differences": []}


def _differences(broker: Any, records: Any, prices: dict[str, Any]) -> list[str]:
    found: list[str] = []
    broker_qty = {str(row["symbol"]): Decimal(str(row.get("qty") or "0")) for row in broker.positions()}
    ours = ledger.positions(records)
    for symbol in sorted(set(broker_qty) | set(ours)):
        if broker_qty.get(symbol, Decimal("0")) != ours.get(symbol, Decimal("0")):
            found.append(f"quantity:{symbol}")
    cash = Decimal(str(broker.account().get("cash") or "0"))
    if abs(ledger.cash_real(records) - cash) > _CASH_TOLERANCE:
        found.append("cash")
    del prices
    return found


def _dividends_on(dividends: list[dict[str, Any]] | None, day: str, dates: list[str]) -> list[dict[str, Any]]:
    rows = dividends or []
    dated = [row for row in rows if str(row.get("exDate") or "")[:10] == day]
    if any(row.get("exDate") for row in rows):
        return dated
    return rows if dates and day == dates[-1] else []


def _since(records: Any) -> str:
    return ledger.activity_since(records)


def _gross(records: Any, prices: dict[str, Any]) -> Decimal:
    equity = ledger.equity(prices, records)
    if equity <= 0:
        return Decimal("0")
    gross = Decimal("0")
    for symbol, quantity in ledger.positions(records).items():
        gross += abs(quantity) * Decimal(str(prices.get(symbol) or "0"))
    return gross / equity


def _trip(differences: list[str], records: Any, now: str) -> None:
    try:
        import breakers

        breakers.trip("ledger_mismatch", "reconcile differed", {"differences": differences}, records, now)
    except Exception:
        return
