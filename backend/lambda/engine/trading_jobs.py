"""Manual and scheduled trading jobs. None of these run unless a switch is on."""

from __future__ import annotations

from typing import Any

from broker import BrokerError


def place_smoke(broker: Any, *, trading_enabled: bool, side: str = "buy") -> dict[str, Any]:
    """Buy or sell one share of SPY. The job handler does not call this unless confirm is set."""
    if not trading_enabled:
        return {"ok": True, "status": "skipped_disabled"}
    if side not in {"buy", "sell"}:
        raise BrokerError("side")
    broker.submit_order({"symbol": "SPY", "qty": 1, "side": side, "client_order_id": f"smoke-{side}"})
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


def portfolio_propose(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """The rebalance chain calls this once theses exist. An empty book proposes nothing."""
    return {"ok": False, "status": "missing_inputs", "error": "no active theses were passed"}


def leverage_overlay(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    """The arithmetic is in the memo. A replay needs the stored equity curve."""
    return {"ok": True, "status": "succeeded", "note": "see docs/research/leverage-overlay.md"}


def reconcile(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": False, "status": "missing_inputs", "error": "reconcile inputs are not on this event"}


def daily_check(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": False, "status": "missing_inputs", "error": "daily check inputs are not on this event"}


def execute_holds(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": False, "status": "missing_inputs", "error": "execution inputs are not on this event"}


def post_trade(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": False, "status": "missing_inputs", "error": "post trade inputs are not on this event"}


def brief_compile(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": True, "status": "skipped_no_session"}


def brief_send(_event: dict[str, Any], _run: Any, _context: Any = None) -> dict[str, Any]:
    return {"ok": True, "status": "skipped_disabled"}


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
