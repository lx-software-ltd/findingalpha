"""Send held orders when the market is open. Buys wait until the sells are final."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import holds
import orders
import timeutil

logger = logging.getLogger(__name__)

_NEW_YORK = ZoneInfo("America/New_York")
_FINAL = frozenset({"filled", "partially_filled", "canceled", "rejected", "expired"})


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
            sectors=_sectors(),
            target_level=target_level,
            trading_enabled=True,
            sides=frozenset({"sell"}),
            blockers=blockers,
            buys_halted=_buys_halted(records, register),
        )
        submitted.extend(result["submitted"])
        for hold in holds.due(now, records).get(batch_id, []):
            if hold["side"] == "sell":
                hold["status"] = "executing"
                records.put(hold)
    return {"ok": True, "status": "succeeded", "submitted": submitted}


def post_trade(broker: Any, records: Any, now: str) -> dict[str, Any]:
    """Book fills and count rejections. An order the broker still has open stays submitted."""
    import ledger

    activities = broker.activities_since(ledger.activity_since(records))
    ledger.book_fills(activities, records)
    rejected = 0
    for order in records.query_pk(orders.PK, "ORDER#"):
        if order.get("status") != "submitted":
            continue
        match = broker.order_by_client_id(order["orderId"]) or {}
        status = str(match.get("status") or "")
        if status not in _FINAL:
            continue
        if status == "rejected":
            rejected += 1
        filled = _broker_number(match.get("filled_qty"))
        average = _broker_number(match.get("filled_avg_price"))
        fields: dict[str, Any] = {}
        if filled is not None:
            fields["filledQty"] = filled
        if average is not None:
            fields["filledAvgPrice"] = average
        orders.transition(order["orderId"], "submitted", status, records, **fields)
        _settle_hold(records, order["orderId"], status)
    if rejected >= 3:
        import breakers

        breakers.trip("order_rejects", "three orders rejected", {"count": rejected}, records, now)
    return {"ok": True, "status": "succeeded", "rejected": rejected}


def _past_cutoff(now: str) -> bool:
    try:
        moment = timeutil.parse_iso_strict(now).astimezone(_NEW_YORK)
    except ValueError:
        return True
    return (moment.hour, moment.minute) >= (15, 30)


def _broker_number(value: object) -> float | None:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    return number


def _settle_hold(records: Any, order_id: str, status: str) -> None:
    settled = "executed" if status in {"filled", "partially_filled"} else "not_filled"
    for hold in holds._holds(records):
        if hold.get("orderId") != order_id or hold.get("status") not in {"pending", "executing"}:
            continue
        hold["status"] = settled
        records.put(hold)


def continue_open(
    *,
    broker: Any,
    records: Any,
    register: dict[str, Any],
    prices: dict[str, float],
    now: str,
    trading_enabled: bool,
    target_level: float = 1.0,
    blockers: Any = None,
) -> dict[str, Any]:
    """Submit buys whose sells are final. Nothing new goes out after 15:30 New York."""
    if _past_cutoff(now) or not broker.clock().get("is_open") or not trading_enabled:
        return {"ok": True, "status": "deferred", "submitted": []}
    submitted: list[str] = []
    seen: set[str] = set()
    due = set(holds.due(now, records))
    halted = _buys_halted(records, register)
    sector_map = _sectors()
    for order in records.query_pk(orders.PK, "ORDER#"):
        batch_id = str(order.get("batchId") or "")
        if not batch_id or batch_id in seen or order.get("side") != "buy" or order.get("status") != "held":
            continue
        if batch_id not in due:
            continue
        seen.add(batch_id)
        result = orders.continue_batch(
            batch_id,
            broker,
            records=records,
            register=register,
            prices=prices,
            universe=set(prices),
            sectors=sector_map,
            target_level=target_level,
            trading_enabled=True,
            blockers=blockers,
            buys_halted=halted,
        )
        submitted.extend(result.get("submitted") or [])
    return {"ok": True, "status": "succeeded", "submitted": submitted}


def _defer(records: Any, today: date, holidays: set[date]) -> None:
    session = holds.next_session(today, holidays)
    execute_at = holds.session_execute_at(session)
    for item in holds._holds(records):
        if item.get("status") == "pending":
            item["executeAt"] = execute_at
            records.put(item)


def _block_due(records: Any, now: str, reasons: list[str]) -> None:
    for grouped in holds.due(now, records).values():
        for item in grouped:
            item["status"] = "blocked"
            records.put(item)
            orders.mark_blocked(item["orderId"], records, reasons)


def _sectors() -> dict[str, str]:
    """Sectors from the newest universe. An empty map fails a buy closed rather than as one sector."""
    try:
        import cycle_data

        return cycle_data.sectors()
    except Exception as exc:
        logger.warning("sectors unavailable error=%s", type(exc).__name__)
        return {}


def _buys_halted(records: Any, register: dict[str, Any]) -> bool:
    try:
        import cycle_load
        import leverage

        return leverage.buys_halted(leverage.drawdown(cycle_load._series(records)), register)
    except Exception as exc:
        logger.warning("drawdown unavailable error=%s", type(exc).__name__)
        return True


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
