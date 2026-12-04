"""Read-only portfolio, hold, brief, breaker, and gate routes."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

import tax
from http_common import _json_response
from router import Route

PK = "PORTFOLIO#paper"


def summary(_event: dict[str, Any]) -> dict[str, Any]:
    snaps = _rows("SNAP#")
    latest = snaps[-1] if snaps else {}
    return _json_response(200, {"snapshot": latest, "estateLabel": tax.LABEL})


def positions(_event: dict[str, Any]) -> dict[str, Any]:
    import ledger
    import store

    held = ledger.positions(store)
    rows = [{"symbol": symbol, "quantity": str(quantity)} for symbol, quantity in sorted(held.items())]
    return _json_response(200, {"positions": rows})


def history(_event: dict[str, Any]) -> dict[str, Any]:
    return _json_response(200, {"history": _rows("SNAP#")})


def ledger_entries(_event: dict[str, Any]) -> dict[str, Any]:
    return _json_response(200, {"entries": _rows("LEDGER#")})


def list_holds(_event: dict[str, Any]) -> dict[str, Any]:
    """Holds, with the order quantity filled in when the hold row does not store one."""
    holds = _rows("HOLD#")
    orders = {str(row.get("orderId") or ""): row for row in _rows("ORDER#")}
    for hold in holds:
        if hold.get("quantity") not in (None, ""):
            continue
        order = orders.get(str(hold.get("orderId") or ""))
        if order and order.get("quantity") not in (None, ""):
            hold["quantity"] = order["quantity"]
    return _json_response(200, {"holds": holds})


def veto_hold(event: dict[str, Any]) -> dict[str, Any]:
    import holds
    import store
    import timeutil
    from http_common import _claims

    hold_id = _tail(event, "veto")
    note = str(_body(event).get("note") or "veto from the dashboard")
    try:
        row = holds.veto(hold_id, str(_claims(event).get("sub") or ""), note, store, timeutil.now_iso())
    except holds.HoldError as exc:
        return _json_response(exc.status, {"error": str(exc)})
    return _json_response(200, {"hold": row})


def list_briefs(_event: dict[str, Any]) -> dict[str, Any]:
    import store

    return _json_response(200, {"briefs": store.query_gsi1("BRIEFS")})


def list_breakers(_event: dict[str, Any]) -> dict[str, Any]:
    import breakers
    import store

    rows = []
    facts = breakers.observed(store)
    for name in breakers.SCOPES:
        row = store.get(f"BREAKER#{name}", "STATE") or {"name": name, "tripped": False, "scope": breakers.SCOPES[name]}
        allowed, why = breakers.can_reset(name, facts)
        rows.append({**row, "canReset": allowed, "resetBlockedReason": why})
    return _json_response(200, {"breakers": rows})


def reset_breaker(event: dict[str, Any]) -> dict[str, Any]:
    import breakers
    import store
    import timeutil
    from http_common import _claims, error_body

    name = _tail(event, "reset")
    body = _body(event)
    try:
        row = breakers.reset(
            name,
            str(_claims(event).get("sub") or ""),
            str(body.get("note") or ""),
            store,
            breakers.observed(store),
            timeutil.now_iso(),
        )
    except breakers.BreakerError as exc:
        return _json_response(400, error_body(400, str(exc)))
    return _json_response(200, {"breaker": row})


def gate_report(_event: dict[str, Any]) -> dict[str, Any]:
    from zoneinfo import ZoneInfo

    import gate
    import methodology
    import store
    import timeutil

    today = timeutil.utc_now().astimezone(ZoneInfo("America/New_York")).date()
    evidence, started = gate.observed(store, methodology.load(), today)
    results = gate.evaluate(today.isoformat(), evidence)
    return _json_response(
        200,
        {
            "phase": gate.phase(results, paper_started=started),
            "results": results,
            "report": gate.report(today.isoformat(), results, "Paper performance is not available yet."),
        },
    )


def _body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body")
    if isinstance(raw, dict):
        return raw
    if event.get("isBase64Encoded") and isinstance(raw, str) and raw:
        try:
            raw = base64.b64decode(raw, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError, binascii.Error):
            return {}
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _rows(prefix: str) -> list[dict[str, Any]]:
    import store

    return store.query_pk(PK, prefix)


def _tail(event: dict[str, Any], marker: str) -> str:
    path = str((event.get("requestContext") or {}).get("http", {}).get("path") or "")
    parts = [part for part in path.split("/") if part]
    if marker in parts:
        return parts[parts.index(marker) - 1]
    return parts[-1] if parts else ""


def _is_veto(method: str, path: str) -> bool:
    parts = [part for part in path.split("/") if part]
    return method == "POST" and len(parts) == 3 and parts[0] == "holds" and parts[2] == "veto"


def _is_reset(method: str, path: str) -> bool:
    parts = [part for part in path.split("/") if part]
    return method == "POST" and len(parts) == 3 and parts[0] == "breakers" and parts[2] == "reset"


ROUTES = (
    Route("GET", "/portfolio/summary", summary, "jwt", key_scope="portfolio"),
    Route("GET", "/portfolio/positions", positions, "jwt", key_scope="portfolio"),
    Route("GET", "/portfolio/history", history, "jwt", key_scope="portfolio"),
    Route("GET", "/ledger", ledger_entries, "jwt", key_scope="portfolio"),
    Route("GET", "/holds", list_holds, "jwt", key_scope="portfolio"),
    Route("POST", "/holds/", veto_hold, "jwt", match=_is_veto, key_scope="operate", key_write=True),
    Route("GET", "/briefs", list_briefs, "jwt", key_scope="portfolio"),
    Route("GET", "/breakers", list_breakers, "jwt", key_scope="system"),
    Route("POST", "/breakers/", reset_breaker, "jwt", match=_is_reset, key_write=True),
    Route("GET", "/gate", gate_report, "jwt", key_scope="system"),
)
