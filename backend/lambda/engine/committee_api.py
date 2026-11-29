"""Reads for committee runs, theses, proposals, and costs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from http_common import _json_response, not_found

_HIDDEN = {"pk", "sk", "gsi1pk", "gsi1sk"}


def is_run(method: str, path: str) -> bool:
    parts = path.strip("/").split("/")
    return method == "GET" and parts == ["committee", "runs", parts[-1]] and len(parts) == 3 and bool(parts[-1])


def is_thesis(method: str, path: str) -> bool:
    parts = path.strip("/").split("/")
    return method == "GET" and len(parts) == 2 and parts[0] == "theses" and bool(parts[1])


def list_runs(_event: dict[str, Any]) -> dict[str, Any]:
    import store

    rows = [_public(item) for item in store.query_gsi1("COMMITTEE_RUNS") if item.get("sk") == "META"]
    rows.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
    return _json_response(200, {"runs": rows})


def get_run(event: dict[str, Any]) -> dict[str, Any]:
    import store

    run_id = _tail(event, "runs")
    if not run_id:
        return not_found()
    meta = store.get(f"COMMITTEE#{run_id}", "META")
    if not meta:
        return not_found()
    cases = [_public(item) for item in store.query_pk(f"COMMITTEE#{run_id}", "CASE#")]
    body = _public(meta)
    body["cases"] = cases
    return _json_response(200, body)


def list_theses(_event: dict[str, Any]) -> dict[str, Any]:
    import store

    rows = [_public(item) for item in store.query_gsi1("THESIS_ACTIVE")]
    rows.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
    return _json_response(200, {"theses": rows})


def get_thesis(event: dict[str, Any]) -> dict[str, Any]:
    import store

    symbol = _tail(event, "theses")
    if not symbol:
        return not_found()
    versions = [_public(item) for item in store.query_pk(f"THESIS#{symbol}")]
    if not versions:
        return not_found()
    versions.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
    return _json_response(200, {"symbol": symbol, "versions": versions})


def list_proposals(_event: dict[str, Any]) -> dict[str, Any]:
    import store

    rows = [_public(item) for item in store.query_gsi1("PROPOSALS") if item.get("sk") == "META"]
    rows.sort(key=lambda item: str(item.get("createdAt") or ""), reverse=True)
    return _json_response(200, {"proposals": rows})


def costs(_event: dict[str, Any]) -> dict[str, Any]:
    import costs as cost_summary

    return _json_response(200, cost_summary.summary())


def _tail(event: dict[str, Any], marker: str) -> str:
    parts = _path(event).strip("/").split("/")
    if len(parts) == 3 and parts[0] == marker:
        return ""
    if marker == "runs" and len(parts) == 3 and parts[0] == "committee" and parts[1] == "runs":
        return parts[2]
    if len(parts) == 2 and parts[0] == marker:
        return parts[1]
    return ""


def _path(event: dict[str, Any]) -> str:
    return str(((event.get("requestContext") or {}).get("http") or {}).get("path") or "")


def _public(item: dict[str, Any]) -> dict[str, Any]:
    return {key: _plain(value) for key, value in item.items() if key not in _HIDDEN}


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value
