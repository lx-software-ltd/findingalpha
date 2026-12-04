"""Send held orders when the market is open. Buys wait until the sells are final."""

from __future__ import annotations

from datetime import date
from typing import Any

import holds
import orders


def execute_holds(
    *,
    broker: Any,
    records: Any,
    register: dict[str, Any],
    prices: dict[str, float],
    now: str,
    today: date,
    newest_price_date: str,
    previous_session: str,
    trading_enabled: bool,
    holidays: set[date] | None = None,
    target_level: float = 1.0,
    blockers: Any = None,
) -> dict[str, Any]:
    """Sells only. A closed market, a stale file, or the switch off sends nothing."""
    if not broker.clock().get("is_open"):
        _defer(records, today, holidays or set())
        return {"ok": True, "status": "deferred"}
    holds.expire_old(today, records, int(register["execution"]["holdExpiresAfterSessions"]), holidays)
    if not trading_enabled or newest_price_date < previous_session:
        _block_due(records, now, ["switch" if not trading_enabled else "stale"])
        if newest_price_date < previous_session:
            import breakers

            breakers.trip("data_stale", "prices are older than the previous session", {}, records, now)
        return {"ok": True, "status": "blocked", "submitted": []}
    submitted: list[str] = []
    for batch_id in holds.due(now, records):
        _move_price(records, batch_id, prices, register)
        result = orders.submit_batch(
            batch_id,
            broker,
            records=records,
            register=register,
            prices=prices,
            universe=set(prices),
            sectors={symbol: "book" for symbol in prices},
            target_level=target_level,
            trading_enabled=True,
            sides=frozenset({"sell"}),
            blockers=blockers,
        )
        submitted.extend(result["submitted"])
        for hold in holds.due(now, records).get(batch_id, []):
            if hold["side"] == "sell":
                hold["status"] = "executing"
                records.put(hold)
    return {"ok": True, "status": "succeeded", "submitted": submitted}


def post_trade(broker: Any, records: Any, now: str) -> dict[str, Any]:
    """Book fills and count rejections. An unfilled order is not retried."""
    import ledger

    activities = broker.activities_since("1970-01-01T00:00:00Z")
    ledger.book_fills(activities, records)
    rejected = 0
    for order in records.query_pk(orders.PK, "ORDER#"):
        if order.get("status") != "submitted":
            continue
        match = broker.order_by_client_id(order["orderId"])
        status = str((match or {}).get("status") or "canceled")
        mapped = status if status in {"filled", "partially_filled", "canceled", "rejected", "expired"} else "canceled"
        if mapped == "rejected":
            rejected += 1
        orders.transition(order["orderId"], "submitted", mapped, records)
    if rejected >= 3:
        import breakers

        breakers.trip("order_rejects", "three orders rejected", {"count": rejected}, records, now)
    return {"ok": True, "status": "succeeded", "rejected": rejected}


def _defer(records: Any, today: date, holidays: set[date]) -> None:
    session = holds.next_session(today, holidays)
    for item in holds._holds(records):
        if item.get("status") == "pending":
            item["executeAt"] = f"{session.isoformat()}T09:45:00-05:00"
            records.put(item)


def _block_due(records: Any, now: str, reasons: list[str]) -> None:
    for grouped in holds.due(now, records).values():
        for item in grouped:
            item["status"] = "blocked"
            records.put(item)
            orders.mark_blocked(item["orderId"], records, reasons)


def _move_price(records: Any, batch_id: str, prices: dict[str, float], register: dict[str, Any]) -> None:
    limit = float(register["execution"]["maxPriceMoveSinceProposal"])
    for order in orders._batch(records, batch_id):
        if order.get("side") != "buy" or order.get("status") != "held":
            continue
        reference = float(order.get("referencePrice") or 0)
        last = prices.get(order["symbol"])
        if reference <= 0 or last is None:
            continue
        if abs(last - reference) / reference > limit:
            orders.mark_blocked(order["orderId"], records, ["price_move"])
