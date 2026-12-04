"""Stages after the committee: leverage level, target book, orders and holds, and the brief.

The committee is stages 1 and 2. This runs when its run ends, and again by hand
through ``portfolio_propose``. A batch that already has orders is not proposed twice.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

import holds
import leverage
import orders
import portfolio

logger = logging.getLogger(__name__)

PK = "REBALANCE#paper"
_FINAL = frozenset({"proposed", "no_orders"})


def after_committee(run_id: str, status: str, counts: dict[str, Any]) -> None:
    """Propose the book, then close the parent job row. A failed proposal fails the row."""
    import job_runs

    final = status
    if status in {"succeeded", "stopped_budget"}:
        try:
            outcome = propose(run_id, counts=counts, budget_stopped=status == "stopped_budget")
        except Exception as exc:
            logger.error("rebalance proposal failed run=%s error=%s", run_id, type(exc).__name__)
            outcome = {"ok": False}
        if not outcome.get("ok") and status == "succeeded":
            final = "proposal_failed"
    job_runs.settle_monthly_rebalance(run_id, final, counts)


def propose(
    run_id: str,
    *,
    counts: dict[str, Any] | None = None,
    budget_stopped: bool = False,
    records: Any = None,
    register: dict[str, Any] | None = None,
    today: date | None = None,
    now: str | None = None,
    trading_enabled: bool | None = None,
    leverage_enabled: bool | None = None,
    theses: list[dict[str, Any]] | None = None,
    screen_rows: list[dict[str, Any]] | None = None,
    closes: dict[str, float] | None = None,
    market: dict[str, float] | None = None,
    send: Any = None,
) -> dict[str, Any]:
    """Run stages 3 to 6 for one committee run."""
    import cycle_load
    import timeutil

    records = cycle_load._records(records)
    batch = f"rebalance-{run_id}"
    previous = records.get(PK, f"RUN#{run_id}") or {}
    if previous.get("status") in _FINAL:
        return {"ok": True, "status": "unchanged", "batchId": batch}
    day = today or cycle_load._today()
    stamp = now or timeutil.now_iso()
    trading = _switch("tradingEnabled") if trading_enabled is None else trading_enabled
    if not trading:
        result: dict[str, Any] = {"ok": True, "status": "skipped_disabled", "orders": [], "notes": []}
    elif not cycle_load._opened(records):
        result = {"ok": True, "status": "skipped_no_book", "orders": [], "notes": []}
    else:
        loaded = cycle_load._register(register)
        active = theses if theses is not None else cycle_load._theses()
        lever = _switch("leverageEnabled") if leverage_enabled is None else leverage_enabled
        result = _stages(records, loaded, active, screen_rows, closes, market, lever, batch, day, stamp)
    if budget_stopped:
        result.setdefault("notes", []).append("The committee stopped on its budget. Earlier theses were used.")
    _record(records, run_id, batch, result, stamp)
    if result.get("ok"):
        result["brief"] = _brief(records, day, stamp, result, counts or {}, theses, send)
    return result


def _stages(
    records: Any,
    register: dict[str, Any],
    theses: list[dict[str, Any]],
    screen_rows: list[dict[str, Any]] | None,
    closes: dict[str, float] | None,
    market: dict[str, float] | None,
    leverage_on: bool,
    batch: str,
    day: date,
    stamp: str,
) -> dict[str, Any]:
    import breakers
    import cycle_load
    import ledger
    import methodology

    notes: list[str] = []
    held = {symbol: float(quantity) for symbol, quantity in ledger.positions(records).items() if quantity}
    by_symbol = {str(item["symbol"]): item for item in theses if item.get("symbol")}
    rows = screen_rows if screen_rows is not None else _screen_rows(set(by_symbol) | set(held))
    sectors = {str(row["symbol"]): str(row.get("sector") or "") for row in rows if row.get("symbol")}
    series = cycle_load._series(records)
    drawdown = leverage.drawdown(series)
    if leverage_on and market is None:
        market = _market()
    level = leverage.target_level(cycle_load._level(records), market, drawdown, register, leverage_on, True)
    cycle_load.remember_level(records, level, leverage_on)
    arguments = (list(by_symbol.values()), rows, sectors, level, register, held)
    target = portfolio.build_target(*arguments)
    priced = closes if closes is not None else (cycle_load._closes()[0] or {})
    _store_shadow(records, day, stamp, arguments, rows, priced)
    missing_held = sorted(symbol for symbol in held if symbol not in priced)
    if missing_held:
        return {"ok": False, "status": "failed", "error": "prices missing", "symbols": missing_held}
    for symbol in sorted(symbol for symbol in target if symbol not in priced):
        target.pop(symbol)
        notes.append(f"{symbol} has no price for the session and was left out.")
    if portfolio.under_invested(target, register):
        notes.append(f"{len(target)} names qualify, fewer than the minimum. The rest stays in cash.")
    prices = {symbol: float(priced[symbol]) for symbol in set(target) | set(held)}
    equity = float(ledger.equity(prices, records))
    ranked = any(isinstance(row.get("rank"), int) for row in rows)
    intents = portfolio.diff(target, held, equity, prices, register, by_symbol, require_citations=ranked)
    blocked = breakers.blocking("buy", records)
    drawdown_halt = leverage.buys_halted(drawdown, register) or "drawdown_halt" in blocked
    other_blocks = [name for name in blocked if name != "drawdown_halt"]
    rotation = register.get("leverage", {}).get("haltBuysFundsRotation", True) is not False
    if other_blocks or (drawdown_halt and not rotation):
        if any(item["side"] == "buy" for item in intents):
            notes.append("Buys are halted. Only sales were proposed.")
        intents = [item for item in intents if item["side"] == "sell"]
    elif drawdown_halt:
        if any(item["side"] == "buy" for item in intents):
            notes.append("Buys are limited to sale proceeds.")
        intents = portfolio.limit_buys_to_sell_proceeds(intents, prices)
    base = {"level": level, "target": target, "notes": notes, "equity": equity}
    if not intents:
        return {"ok": True, "status": "no_orders", "orders": [], **base}
    thesis_ids = {symbol: _thesis_id(item) for symbol, item in by_symbol.items()}
    written = orders.propose(
        intents,
        thesis_ids,
        methodology.register_hash(register),
        "rebalance",
        prices,
        records=records,
        batch_id=batch,
        now=stamp,
    )
    replaced = holds.supersede(batch, {str(item["symbol"]) for item in written}, records)
    created = holds.create_for_batch(batch, records, today=day)
    return {
        "ok": True,
        "status": "proposed",
        "batchId": batch,
        "orders": [_summary(item, equity) for item in written],
        "holds": len(created),
        "superseded": len(replaced),
        **base,
    }


def _record(records: Any, run_id: str, batch: str, result: dict[str, Any], stamp: str) -> None:
    records.put(
        {
            "pk": PK,
            "sk": f"RUN#{run_id}",
            "runId": run_id,
            "batchId": batch,
            "status": str(result.get("status") or ""),
            "orders": len(result.get("orders") or []),
            "notes": list(result.get("notes") or []),
            "error": str(result.get("error") or ""),
            "at": stamp,
        }
    )


def _brief(
    records: Any,
    day: date,
    stamp: str,
    result: dict[str, Any],
    counts: dict[str, Any],
    theses: list[dict[str, Any]] | None,
    send: Any,
) -> dict[str, Any]:
    import brief
    import brief_email
    import brief_view
    import cycle_load

    active = theses if theses is not None else cycle_load._theses()
    view = brief_view.build(records, day.isoformat(), theses=active)
    view["rebalance"] = _rebalance_section(result, counts, active)
    view.setdefault("system", {})["proposal"] = str(result.get("status") or "")
    document = brief.compile(day.isoformat(), "rebalance", view)
    brief.store_brief(document, records)
    try:
        return brief_email.deliver(document, records, stamp, sender=send)
    except Exception as exc:
        logger.error("rebalance brief send failed error=%s", type(exc).__name__)
        return {"sent": False, "reason": "send_failed"}


def _rebalance_section(
    result: dict[str, Any], counts: dict[str, Any], theses: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    tally = ", ".join(f"{key} {counts[key]}" for key in ("buy", "hold", "avoid", "invalid", "failed") if key in counts)
    items: list[dict[str, Any]] = [{"kind": "decisions", "text": tally or "No committee counts."}]
    texts = {str(item.get("symbol")): str(item.get("thesis") or "") for item in theses}
    for order in result.get("orders") or []:
        if order["side"] == "buy":
            items.append(
                {"kind": "entering", "symbol": order["symbol"], "text": _two_sentences(texts.get(order["symbol"], ""))}
            )
        elif order["reason"] == "thesis_exit":
            items.append({"kind": "leaving", "symbol": order["symbol"], "text": "No active thesis."})
    for note in result.get("notes") or []:
        items.append({"kind": "note", "text": str(note)})
    if result.get("status") == "skipped_disabled":
        items.append({"kind": "note", "text": "Trading is off. No orders were proposed."})
    if result.get("status") == "skipped_no_book":
        items.append({"kind": "note", "text": "The paper book is not open yet. Run broker_setup first."})
    return items


def _summary(order: dict[str, Any], equity: float) -> dict[str, Any]:
    weight = float(order["quantity"]) * float(order["referencePrice"]) / equity if equity > 0 else 0.0
    return {
        "orderId": order["orderId"],
        "symbol": order["symbol"],
        "side": order["side"],
        "reason": order["reason"],
        "weight": round(weight, 4),
    }


def _two_sentences(text: str) -> str:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:2])[:400]


def _thesis_id(thesis: dict[str, Any]) -> str:
    return f"{thesis.get('symbol')}/{thesis.get('sk') or thesis.get('createdAt') or 'active'}"


def _screen_rows(symbols: set[str]) -> list[dict[str, Any]]:
    """The newest screen, including ranks. A failure leaves the book unranked."""
    try:
        import cycle_data

        return cycle_data.screen_rows(symbols)
    except Exception:
        logger.warning("screen rows unavailable")
        return []


def _store_shadow(
    records: Any,
    day: date,
    stamp: str,
    arguments: tuple[Any, ...],
    rows: list[dict[str, Any]],
    priced: dict[str, float],
) -> None:
    """The screen book before committee vetoes, kept beside the paper book.

    A name with no price is left out, matching the book that can actually trade.
    """
    if not any(isinstance(row.get("rank"), int) for row in rows):
        return
    shadow = portfolio.build_target(*arguments, apply_vetoes=False, require_thesis=False)
    for symbol in [symbol for symbol in shadow if symbol not in priced]:
        shadow.pop(symbol)
    records.put(
        {
            "pk": "SHADOW#paper",
            "sk": f"BOOK#{day.isoformat()}",
            "date": day.isoformat(),
            "symbols": sorted(shadow),
            "weights": {symbol: round(weight, 4) for symbol, weight in shadow.items()},
            "at": stamp,
        }
    )


def _market() -> dict[str, float] | None:
    """SPY trend and volatility for the leverage decision. Missing data steps down."""
    try:
        import cycle_data
        import cycle_load

        return cycle_data.market(cycle_load._today().isoformat())
    except Exception as exc:
        logger.warning("market state unavailable error=%s", type(exc).__name__)
        return None


def _switch(name: str) -> bool:
    import kill_switch

    return kill_switch.is_enabled(name)
