"""Proposed orders. A batch is submitted only when the limits and the switch agree."""

from __future__ import annotations

import math
import uuid
from typing import Any

import limits
from broker import BrokerError
from store import ConditionNotMet

PK = "PORTFOLIO#paper"

_LEGAL = {
    ("proposed", "held"),
    ("held", "submitted"),
    ("submitted", "filled"),
    ("submitted", "partially_filled"),
    ("submitted", "canceled"),
    ("submitted", "rejected"),
    ("held", "rejected"),
    ("submitted", "expired"),
    ("held", "expired"),
    ("proposed", "vetoed"),
    ("held", "vetoed"),
    ("proposed", "blocked"),
    ("held", "blocked"),
}

_REASONS = frozenset({"rebalance", "thesis_exit", "leverage_step_down", "risk_trim"})


class OrderError(Exception):
    """An order cannot make that move."""


def propose(
    intents: list[dict[str, Any]],
    thesis_ids: dict[str, str],
    register_hash: str,
    reason: str,
    prices: dict[str, float],
    *,
    records: Any,
    batch_id: str | None = None,
    now: str = "",
) -> list[dict[str, Any]]:
    """Write one proposed order per intent. ``orderId`` is a UUID."""
    if reason not in _REASONS:
        raise OrderError("reason")
    batch = batch_id or str(uuid.uuid4())
    written: list[dict[str, Any]] = []
    for intent in intents:
        symbol = str(intent["symbol"])
        order_id = str(uuid.uuid4())
        item = {
            "pk": PK,
            "sk": f"ORDER#{order_id}",
            "orderId": order_id,
            "batchId": batch,
            "symbol": symbol,
            "side": intent["side"],
            "quantity": int(intent["quantity"]),
            "referencePrice": float(prices[symbol]),
            "thesisId": thesis_ids.get(symbol, ""),
            "registerHash": register_hash,
            "reason": str(intent.get("reason") or reason),
            "status": "proposed",
            "createdAt": now,
        }
        records.put(item)
        written.append(item)
    return written


def transition(order_id: str, from_status: str, to_status: str, records: Any, **fields: Any) -> None:
    """Move one order. A second worker that lost the race gets ``ConditionNotMet``."""
    if (from_status, to_status) not in _LEGAL:
        raise OrderError(f"illegal {from_status} -> {to_status}")
    values: dict[str, Any] = {":from": from_status, ":set_status": to_status}
    names = {"#status": "status"}
    sets = ["#status = :set_status"]
    for key, value in fields.items():
        token = f":set_{key}"
        values[token] = value
        names[f"#{key}"] = key
        sets.append(f"#{key} = {token}")
    records.update_conditional(PK, f"ORDER#{order_id}", "SET " + ", ".join(sets), values, "#status = :from", names)


def submit_batch(
    batch_id: str,
    broker: Any,
    *,
    records: Any,
    register: dict[str, Any],
    prices: dict[str, float],
    universe: set[str],
    sectors: dict[str, str],
    target_level: float,
    buys_halted: bool = False,
    trading_enabled: bool = False,
    sides: frozenset[str] = frozenset({"buy", "sell"}),
    blockers: Any = None,
) -> dict[str, Any]:
    """Submit held orders. Any limit violation blocks the whole batch."""
    pending = _held(records, batch_id, sides)
    if not pending:
        return {"submitted": [], "blocked": []}
    if not trading_enabled:
        return {"submitted": [], "blocked": []}
    account = broker.account()
    equity = float(account["equity"])
    positions = _position_shares(broker.positions())
    batch_orders = [_limit_order(item) for item in pending]
    violations = limits.check_batch(
        equity,
        positions,
        batch_orders,
        prices,
        register,
        target_level,
        universe=universe,
        sectors=sectors,
        buys_halted=buys_halted,
    )
    if violations:
        for item in pending:
            transition(item["orderId"], "held", "blocked", records, blockedReasons=violations)
        return {"submitted": [], "blocked": violations}
    submitted: list[str] = []
    proceeds = _sell_proceeds(records, batch_id, prices)
    spent = 0.0
    for item in _sells_first(pending):
        reasons = _blocker_reasons(item["side"], blockers)
        funded = False
        rotation = register.get("leverage", {}).get("haltBuysFundsRotation", True) is not False
        if item["side"] == "buy" and reasons == ["drawdown_halt"] and rotation:
            cost = _order_cost(item, prices)
            if spent + cost <= proceeds + max(equity, 0.0) * 0.005:
                funded = True
                spent += cost
        if reasons is None or (reasons and not funded):
            transition(item["orderId"], "held", "blocked", records, blockedReasons=["breaker"])
            continue
        try:
            broker.submit_order(
                {
                    "symbol": item["symbol"],
                    "qty": int(item["quantity"]),
                    "side": item["side"],
                    "client_order_id": item["orderId"],
                }
            )
        except BrokerError as exc:
            transition(item["orderId"], "held", "rejected", records, brokerReason=str(exc))
            continue
        transition(item["orderId"], "held", "submitted", records)
        submitted.append(item["orderId"])
    return {"submitted": submitted, "blocked": []}


def continue_batch(batch_id: str, broker: Any, **kwargs: Any) -> dict[str, Any]:
    """Submit the buys once every sell in the batch is final."""
    records = kwargs["records"]
    orders = _batch(records, batch_id)
    sells = [item for item in orders if item["side"] == "sell"]
    final = {"filled", "partially_filled", "canceled", "rejected", "expired", "vetoed", "blocked"}
    if any(item["status"] not in final for item in sells):
        return {"submitted": [], "waiting": True}
    prices = kwargs.get("prices") or {}
    register = kwargs.get("register") or {}
    rotation = register.get("leverage", {}).get("haltBuysFundsRotation", True) is not False
    reasons = _blocker_reasons("buy", kwargs.get("blockers"))
    if rotation and (reasons == ["drawdown_halt"] or kwargs.get("buys_halted")):
        _fit_buys_to_proceeds(records, orders, prices)
        orders = _batch(records, batch_id)
        if _rotation_funded(orders, prices, _equity(broker)):
            kwargs = {**kwargs, "buys_halted": False}
    return submit_batch(batch_id, broker, sides=frozenset({"buy"}), **kwargs)


def _fit_buys_to_proceeds(records: Any, orders: list[dict[str, Any]], prices: dict[str, float]) -> None:
    """Shrink held buys to the cash the filled sales in this batch raised.

    Quantities were chosen at the proposal prices. A gap at 09:45 must not
    block every buy, and a partial sale must not fund the original quantity.
    """
    proceeds = sum(_settled_value(item, prices) for item in orders if _raises_cash(item))
    buys = [item for item in orders if item.get("side") == "buy" and item.get("status") == "held"]
    buy_value = sum(_order_cost(item, prices) for item in buys)
    if buy_value <= proceeds or buy_value <= 0:
        return
    scale = 0.0 if proceeds <= 0 else proceeds / buy_value
    for item in buys:
        revised = math.floor(_shares(item) * scale)
        if revised <= 0:
            transition(str(item["orderId"]), "held", "blocked", records, blockedReasons=["unfunded"])
        elif revised != int(_shares(item)):
            _revise_quantity(str(item["orderId"]), revised, records)


def _revise_quantity(order_id: str, quantity: int, records: Any) -> None:
    records.update_conditional(
        PK,
        f"ORDER#{order_id}",
        "SET #quantity = :set_quantity",
        {":from": "held", ":set_quantity": int(quantity)},
        "#status = :from",
        {"#quantity": "quantity", "#status": "status"},
    )


def _sell_proceeds(records: Any, batch_id: str, prices: dict[str, float]) -> float:
    """Cash the batch's sales raise. A partial fill counts only the filled shares."""
    total = 0.0
    for item in _batch(records, batch_id):
        if _raises_cash(item):
            total += _settled_value(item, prices)
    return total


def _raises_cash(item: dict[str, Any]) -> bool:
    return item.get("side") == "sell" and item.get("status") in {"held", "submitted", "filled", "partially_filled"}


def _settled_value(item: dict[str, Any], prices: dict[str, float]) -> float:
    shares = _settled_shares(item)
    if shares <= 0:
        return 0.0
    if item.get("status") in {"filled", "partially_filled"}:
        average = _number(item.get("filledAvgPrice"))
        if average is not None and average > 0:
            return shares * average
    return shares * _price(item, prices)


def _settled_shares(item: dict[str, Any]) -> float:
    """Filled shares once the sale is done. An open sale still counts its order."""
    status = str(item.get("status") or "")
    filled = _number(item.get("filledQty"))
    if status == "partially_filled":
        return filled if filled is not None else 0.0
    if status == "filled" and filled is not None:
        return filled
    return _shares(item)


def _order_cost(item: dict[str, Any], prices: dict[str, float]) -> float:
    return _shares(item) * _price(item, prices)


def _shares(item: dict[str, Any]) -> float:
    return _number(item.get("quantity")) or 0.0


def _price(item: dict[str, Any], prices: dict[str, float]) -> float:
    value = _number(prices.get(str(item.get("symbol") or "")))
    return value if value is not None and value > 0 else 0.0


def _number(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _rotation_funded(orders: list[dict[str, Any]], prices: dict[str, float], equity: float) -> bool:
    buy_value = sum(
        _order_cost(item, prices) for item in orders if item.get("side") == "buy" and item.get("status") == "held"
    )
    sell_value = sum(_settled_value(item, prices) for item in orders if _raises_cash(item))
    return buy_value <= sell_value + max(equity, 0.0) * 0.005


def _equity(broker: Any) -> float:
    try:
        return float(broker.account()["equity"])
    except (TypeError, ValueError, KeyError):
        return 0.0


def _blocker_reasons(side: str, blockers: Any) -> list[str] | None:
    """Blocker names. ``None`` means the reader failed and the order stays held."""
    reader = blockers if blockers is not None else _default_blockers
    try:
        found = reader(side)
    except Exception:
        return None
    if isinstance(found, list):
        return [str(item) for item in found]
    return ["breaker"] if found else []


def _blocked_for(side: str, blockers: Any) -> bool:
    reader = blockers if blockers is not None else _default_blockers
    try:
        return bool(reader(side))
    except Exception:
        return True


def _default_blockers(side: str) -> list[str]:
    import breakers
    import store

    return breakers.blocking(side, store)


def _held(records: Any, batch_id: str, sides: frozenset[str]) -> list[dict[str, Any]]:
    return [item for item in _batch(records, batch_id) if item.get("status") == "held" and item.get("side") in sides]


def _batch(records: Any, batch_id: str) -> list[dict[str, Any]]:
    return [item for item in records.query_pk(PK, "ORDER#") if item.get("batchId") == batch_id]


def _sells_first(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(orders, key=lambda item: (item["side"] != "sell", item["symbol"]))


def _limit_order(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": item["symbol"],
        "side": item["side"],
        "quantity": item["quantity"],
        "thesisId": item.get("thesisId") or "",
        "reason": item.get("reason") or "",
    }


def _position_shares(rows: list[dict[str, Any]]) -> dict[str, float]:
    shares: dict[str, float] = {}
    for row in rows:
        quantity = float(row.get("qty") or 0)
        if row.get("side") == "short":
            quantity = -quantity
        shares[str(row["symbol"])] = shares.get(str(row["symbol"]), 0.0) + quantity
    return shares


def mark_blocked(order_id: str, records: Any, reasons: list[str]) -> None:
    """Block a held order. Used when one buy fails its own check."""
    try:
        transition(order_id, "held", "blocked", records, blockedReasons=reasons)
    except ConditionNotMet:
        return
