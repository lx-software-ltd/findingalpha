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
    benchmarks: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Book what the broker reported, then compare quantities and cash."""
    since = _since(records)
    activities = broker.activities_since(since)
    ledger.book_fills(activities, records)
    debits = settlement_debits or {}
    for date in dates:
        ledger.book_dividends(date, _quantities(records), dividends or [], register, records)
        ledger.book_interest(date, debits.get(date, 0), register, records)
    differences = _differences(broker, records, prices)
    body = {
        "equity": str(ledger.equity(prices, records)),
        "cashReal": str(ledger.cash_real(records)),
        "level": level,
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


def _quantities(records: Any) -> dict[str, Decimal]:
    return ledger.positions(records)


def _since(records: Any) -> str:
    snaps = records.query_pk(ledger.PK, "SNAP#")
    if not snaps:
        return "1970-01-01T00:00:00Z"
    return str(snaps[-1].get("date") or "")


def _trip(differences: list[str], records: Any, now: str) -> None:
    try:
        import breakers

        breakers.trip("ledger_mismatch", "reconcile differed", {"differences": differences}, records, now)
    except Exception:
        return
