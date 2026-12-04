"""Manual and scheduled trading jobs. None of these run unless a switch is on."""

from __future__ import annotations

import uuid
from typing import Any

from broker import BrokerError


def place_smoke(broker: Any, *, trading_enabled: bool, side: str = "buy") -> dict[str, Any]:
    """Buy or sell one share of SPY. The job handler does not call this unless confirm is set."""
    if not trading_enabled:
        return {"ok": True, "status": "skipped_disabled"}
    if side not in {"buy", "sell"}:
        raise BrokerError("side")
    broker.submit_order(
        {"symbol": "SPY", "qty": 1, "side": side, "client_order_id": f"smoke-{side}-{uuid.uuid4().hex}"}
    )
    return {"ok": True, "status": "succeeded", "symbol": "SPY", "side": side}


def _confirmed(event: dict[str, Any]) -> bool:
    params = event.get("params")
    return isinstance(params, dict) and params.get("confirm") is True


def broker_smoke(event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Refuse unless the caller set confirm. This build does not start the job."""
    if not _confirmed(event):
        return {"ok": False, "status": "failed", "error": "confirm required"}
    import broker_alpaca
    import http_client
    import kill_switch

    broker = broker_alpaca.from_secret(
        get_json=http_client.get_json,
        post_json=http_client.post_json,
        patch_json=http_client.patch_json,
        leverage_enabled=kill_switch.is_enabled("leverageEnabled"),
    )
    side = "buy"
    params = event.get("params")
    if isinstance(params, dict) and params.get("side") in {"buy", "sell"}:
        side = str(params["side"])
    return place_smoke(broker, trading_enabled=True, side=side)


def broker_setup(event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Configure the paper account and open the ledger. Refuses without confirm."""
    if not _confirmed(event):
        return {"ok": False, "status": "failed", "error": "confirm required"}
    import broker_alpaca
    import http_client
    import kill_switch
    import ledger
    import store
    import timeutil

    broker = broker_alpaca.from_secret(
        get_json=http_client.get_json,
        post_json=http_client.post_json,
        patch_json=http_client.patch_json,
        leverage_enabled=kill_switch.is_enabled("leverageEnabled"),
    )
    broker.configure()
    ledger.open_account(broker.account(), store, timeutil.now_iso())
    return {"ok": True, "status": "succeeded"}


_CONFIRM = frozenset({"broker_setup", "broker_smoke", "breaker_drill"})


def accepted_params(name: str, body: dict[str, Any]) -> str | tuple[dict[str, Any], None] | None:
    """Params for a confirm-gated job, a refusal, or ``None`` when this job is not gated."""
    if name in _CONFIRM:
        if body.get("confirm") is not True:
            return "confirm true is required"
        allowed = {"confirm", "side"} if name == "broker_smoke" else {"confirm"}
        if set(body) - allowed:
            return "only confirm is allowed"
        if name == "broker_smoke" and "side" in body and body.get("side") not in {"buy", "sell"}:
            return "side must be buy or sell"
        params: dict[str, Any] = {"confirm": True}
        if body.get("side") in {"buy", "sell"}:
            params["side"] = body["side"]
        return params, None
    if name == "record_drill":
        memo = body.get("memo")
        if isinstance(memo, str) and memo.startswith("docs/research/drill-") and set(body) == {"memo"}:
            return {"memo": memo}, None
        return "memo path required"
    return None


def portfolio_propose(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Run the rebalance stages again for the newest finished rebalance committee run."""
    import rebalance_chain
    import store

    for meta in store.query_gsi1_latest("COMMITTEE_RUNS", 10):
        if meta.get("rebalance") and meta.get("status") in {"succeeded", "stopped_budget"}:
            return rebalance_chain.propose(
                str(meta["runId"]),
                counts=dict(meta.get("counts") or {}),
                budget_stopped=meta.get("status") == "stopped_budget",
            )
    return {"ok": False, "status": "missing_inputs", "error": "no finished rebalance committee run"}


def leverage_overlay(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """The arithmetic is in the memo. A replay needs the stored equity curve."""
    return {"ok": True, "status": "succeeded", "note": "see docs/research/leverage-overlay.md"}


def reconcile(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    import cycle_load
    import reconcile as reconcile_mod

    spec = cycle_load.reconcile_call()
    if "broker" not in spec:
        return spec
    return reconcile_mod.run(
        spec["broker"],
        spec["records"],
        spec["register"],
        spec["prices"],
        dates=spec["dates"],
        dividends=spec["dividends"],
        settlement_debits=spec.get("settlement_debits"),
        level=float(spec.get("level") or 1.0),
        rules_applied=bool(spec.get("rules_applied")),
    )


def daily_check(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    import cycle_load
    import daily_check as daily_mod
    import holds

    spec = cycle_load.daily_call()
    if "records" not in spec:
        return spec
    day = str(spec["date"])
    today = spec["today"]
    records = spec["records"]
    kwargs = {key: value for key, value in spec.items() if key not in {"date", "today"}}
    result = daily_mod.run(day, **kwargs)
    if result.get("intents"):
        holds.create_for_batch(f"daily-{day}", records, today=today)
    return result


def execute_holds(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    import cycle_load
    import execution

    spec = cycle_load.execution_call()
    if "broker" not in spec:
        return spec
    return execution.execute_holds(**spec)


def post_trade(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    import cycle_load
    import execution

    spec = cycle_load.post_trade_call()
    if "broker" not in spec:
        return spec
    return execution.post_trade(spec["broker"], spec["records"], spec["now"])


def brief_compile(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Build and store the brief for the last New York session."""
    import brief
    import brief_view
    import store

    session = brief_view.last_session()
    if session is None:
        return {"ok": True, "status": "skipped_no_session"}
    document = brief.compile(session, "daily", brief_view.build(store, session))
    brief.store_brief(document, store)
    return {"ok": True, "status": "succeeded", "date": session, "planned": len(document["planned"])}


def brief_send(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Send the stored brief once. A missing brief fails, so a missed morning is visible."""
    import brief_email
    import brief_view
    import store
    import timeutil

    session = brief_view.last_session()
    if session is None:
        return {"ok": True, "status": "skipped_no_session"}
    document = store.get(f"BRIEF#{session}", "DAILY")
    if not document:
        return {"ok": False, "status": "failed", "error": "brief missing"}
    sent = brief_email.deliver(document, store, timeutil.now_iso())
    if sent.get("sent") or sent.get("reason") == "already":
        return {"ok": True, "status": "succeeded", "sent": bool(sent.get("sent"))}
    if sent.get("reason") == "disabled":
        return {"ok": True, "status": "skipped_disabled"}
    return {"ok": False, "status": "failed", "error": str(sent.get("error") or sent.get("reason"))}


def breaker_drill(event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """Trip the data breaker only in paper mode, and only when confirm is set."""
    import config

    if config.broker_mode() != "paper" or not _confirmed(event):
        return {"ok": False, "status": "failed", "error": "paper confirm required"}
    import breakers
    import store
    import timeutil

    breakers.trip("data_stale", "drill", {}, store, timeutil.now_iso())
    return {"ok": True, "status": "succeeded"}


def record_drill(event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    raw_params = event.get("params")
    params = raw_params if isinstance(raw_params, dict) else {}
    memo = str(params.get("memo") or "")
    if not memo.startswith("docs/research/drill-"):
        return {"ok": False, "status": "failed", "error": "memo path required"}
    import store
    import timeutil

    now = timeutil.now_iso()
    store.put({"pk": "DRILL#paper", "sk": f"RUN#{now}", "memo": memo})
    return {"ok": True, "status": "succeeded"}
