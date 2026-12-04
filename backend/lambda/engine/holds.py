"""A hold is a delayed order. It is not an approval."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import orders
import timeutil
from store import ConditionNotMet

_NEW_YORK = ZoneInfo("America/New_York")


class HoldError(Exception):
    """The hold cannot be vetoed from its current status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def next_session(day: date, holidays: set[date]) -> date:
    """The next weekday that is not a holiday. ``day`` itself is not a candidate."""
    cursor = day + timedelta(days=1)
    while cursor.weekday() >= 5 or cursor in holidays:
        cursor += timedelta(days=1)
    return cursor


def session_execute_at(session: date, execute_time: str = "09:45") -> str:
    """09:45 in New York, including the daylight-saving offset."""
    hour, minute = (int(part) for part in execute_time.split(":"))
    return datetime(session.year, session.month, session.day, hour, minute, tzinfo=_NEW_YORK).isoformat()


def create_for_batch(
    batch_id: str,
    records: Any,
    *,
    today: date,
    holidays: set[date] | None = None,
    execute_time: str = "09:45",
) -> list[dict[str, Any]]:
    """One pending hold per proposed order, executing on the next session."""
    session = next_session(today, holidays or set())
    execute_at = session_execute_at(session, execute_time)
    created: list[dict[str, Any]] = []
    for order in orders._batch(records, batch_id):
        if order.get("status") != "proposed":
            continue
        hold_id = str(uuid.uuid4())
        item = {
            "pk": orders.PK,
            "sk": f"HOLD#{hold_id}",
            "holdId": hold_id,
            "orderId": order["orderId"],
            "batchId": batch_id,
            "symbol": order["symbol"],
            "side": order["side"],
            "quantity": order.get("quantity", ""),
            "weightChange": order.get("weightChange", ""),
            "reason": order["reason"],
            "thesisId": order.get("thesisId", ""),
            "executeAt": execute_at,
            "status": "pending",
            "createdAt": today.isoformat(),
            "vetoedAt": "",
            "vetoNote": "",
        }
        records.put(item)
        orders.transition(order["orderId"], "proposed", "held", records)
        created.append(item)
    return created


def veto(hold_id: str, user_sub: str, note: str, records: Any, now: str) -> dict[str, Any]:
    """Pending becomes vetoed. The order moves first, so a sent order cannot be marked vetoed."""
    item = _hold(records, hold_id)
    if item.get("status") == "vetoed":
        return item
    if item.get("status") != "pending":
        raise HoldError(409, item.get("status") or "missing")
    _veto_order(item, records)
    try:
        records.update_conditional(
            orders.PK,
            f"HOLD#{hold_id}",
            "SET #status = :set_status, #vetoedAt = :set_vetoedAt, #vetoNote = :set_vetoNote",
            {":from": "pending", ":set_status": "vetoed", ":set_vetoedAt": now, ":set_vetoNote": note},
            "#status = :from",
            {"#status": "status", "#vetoedAt": "vetoedAt", "#vetoNote": "vetoNote"},
        )
    except Exception as exc:
        fresh = _hold(records, hold_id)
        if fresh.get("status") == "vetoed":
            return fresh
        raise HoldError(409, str(exc)) from None
    records.put({"pk": "AUDIT#hold", "sk": f"VETO#{now}#{hold_id}", "by": user_sub, "note": note})
    return _hold(records, hold_id)


def due(now: str, records: Any) -> dict[str, list[dict[str, Any]]]:
    """Pending holds whose execute instant has arrived, grouped by batch."""
    try:
        moment = timeutil.parse_iso_strict(now)
    except ValueError:
        return {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in _holds(records):
        if item.get("status") != "pending":
            continue
        try:
            execute_at = timeutil.parse_iso_strict(str(item.get("executeAt") or ""))
        except ValueError:
            continue
        if execute_at <= moment:
            grouped.setdefault(str(item["batchId"]), []).append(item)
    return grouped


def expire_old(now: date, records: Any, sessions: int, holidays: set[date] | None = None) -> list[str]:
    """A pending hold more than ``sessions`` sessions past its date expires."""
    expired: list[str] = []
    closed = holidays or set()
    for item in _holds(records):
        if item.get("status") != "pending":
            continue
        start = date.fromisoformat(str(item["executeAt"])[:10])
        if _sessions_between(start, now, closed) > sessions:
            item["status"] = "expired"
            records.put(item)
            _expire_order(item, records)
            expired.append(item["holdId"])
    return expired


def supersede(batch_id: str, symbols: set[str], records: Any) -> list[str]:
    """A newer batch replaces pending holds on the same names. The older ones expire as superseded."""
    replaced: list[str] = []
    for item in _holds(records):
        if item.get("status") != "pending" or item.get("batchId") == batch_id:
            continue
        if str(item.get("symbol") or "") not in symbols:
            continue
        item["status"] = "expired"
        item["note"] = "superseded"
        records.put(item)
        _expire_order(item, records)
        replaced.append(str(item["holdId"]))
    return replaced


def _veto_order(item: dict[str, Any], records: Any) -> None:
    order_id = str(item.get("orderId") or "")
    if not order_id:
        raise HoldError(409, "missing")
    try:
        orders.transition(order_id, "held", "vetoed", records)
    except ConditionNotMet:
        current = records.get(orders.PK, f"ORDER#{order_id}") or {}
        if current.get("status") != "vetoed":
            raise HoldError(409, str(current.get("status") or "order")) from None
    except orders.OrderError as exc:
        raise HoldError(409, str(exc)) from None


def _expire_order(item: dict[str, Any], records: Any) -> None:
    order_id = str(item.get("orderId") or "")
    if not order_id:
        return
    try:
        orders.transition(order_id, "held", "expired", records)
    except (orders.OrderError, ConditionNotMet):
        return


def _sessions_between(start: date, today: date, holidays: set[date]) -> int:
    count = 0
    cursor = start
    while cursor < today:
        if cursor.weekday() < 5 and cursor not in holidays:
            count += 1
        cursor += timedelta(days=1)
    return count


def _holds(records: Any) -> list[dict[str, Any]]:
    return records.query_pk(orders.PK, "HOLD#")


def _hold(records: Any, hold_id: str) -> dict[str, Any]:
    return records.get(orders.PK, f"HOLD#{hold_id}") or {}
