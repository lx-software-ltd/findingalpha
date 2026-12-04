"""Alpaca paper trading. The live host is not called."""

from __future__ import annotations

from typing import Any, Callable
from urllib.parse import quote

import config
from broker import BrokerError
from http_client import HttpStatusError

PAPER_HOST = "https://paper-api.alpaca.markets"
_PAGE_CAP = 50
# Secrets Manager name, not a password.
_SECRET_ID = "findingalpha/alpaca-paper"  # nosec B105
_DUPLICATE = frozenset({409, 422})

JsonCall = Callable[..., Any]


class AlpacaBroker:
    """One paper account. ``repr`` does not include the key."""

    def __init__(
        self,
        secret: dict[str, str],
        *,
        get_json: JsonCall,
        post_json: JsonCall,
        patch_json: JsonCall,
        leverage_enabled: bool,
    ) -> None:
        self._key_id = secret["key_id"]
        self._secret_key = secret["secret_key"]
        self._get = get_json
        self._post = post_json
        self._patch = patch_json
        self._leverage_enabled = leverage_enabled

    def __repr__(self) -> str:
        return "AlpacaBroker(paper)"

    def account(self) -> dict[str, Any]:
        return self._send(self._get, "/v2/account")

    def positions(self) -> list[dict[str, Any]]:
        rows = self._send(self._get, "/v2/positions")
        return rows if isinstance(rows, list) else []

    def clock(self) -> dict[str, Any]:
        try:
            row = self._send(self._get, "/v2/clock")
        except HttpStatusError as exc:
            if exc.status != 404:
                raise
            clocks = self._send(self._get, "/v3/clock?markets=XNYS")
            listed = clocks.get("clocks") if isinstance(clocks, dict) else None
            first = listed[0] if isinstance(listed, list) and listed else {}
            return {"is_open": first.get("phase") == "core", "timestamp": first.get("timestamp")}
        return row if isinstance(row, dict) else {}

    def submit_order(self, order: dict[str, Any]) -> dict[str, Any]:
        symbol = str(order["symbol"])
        quantity = order["qty"]
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise BrokerError("whole shares only")
        asset = self._send(self._get, "/v2/assets/" + quote(symbol, safe=""))
        if not isinstance(asset, dict) or asset.get("class") != "us_equity":
            raise BrokerError("not a us equity")
        body = {
            "symbol": symbol,
            "qty": str(quantity),
            "side": order["side"],
            "type": "market",
            "time_in_force": "day",
            "client_order_id": str(order["client_order_id"])[:128],
        }
        try:
            return self._send(self._post, "/v2/orders", body)
        except HttpStatusError as exc:
            if exc.status not in _DUPLICATE:
                raise BrokerError(str(exc)) from None
            return self.order_by_client_id(body["client_order_id"])

    def order_by_client_id(self, order_id: str) -> dict[str, Any]:
        path = "/v2/orders:by_client_order_id?" + _query({"client_order_id": order_id})
        return self._send(self._get, path)

    def orders_since(self, iso: str) -> list[dict[str, Any]]:
        return self._pages("/v2/orders", {"status": "all", "after": iso, "limit": "500", "direction": "asc"}, 500)

    def activities_since(self, iso: str) -> list[dict[str, Any]]:
        return self._pages("/v2/account/activities", {"after": iso, "page_size": "100"}, 100)

    def _pages(self, path: str, params: dict[str, str], page_size: int) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        cursor = ""
        for _ in range(_PAGE_CAP):
            query = dict(params)
            if cursor:
                query["page_token"] = cursor
            batch, cursor = _pages_of(self._send(self._get, path + "?" + _query(query)), page_size)
            rows.extend(batch)
            if not cursor or cursor in seen:
                return rows
            seen.add(cursor)
        raise BrokerError("page limit")

    def configure(self) -> dict[str, Any]:
        body: dict[str, Any] = {"no_shorting": True}
        if not self._leverage_enabled:
            body["max_margin_multiplier"] = "1"
        return self._send(self._patch, "/v2/account/configurations", body)

    def _headers(self) -> dict[str, str]:
        return {"APCA-API-KEY-ID": self._key_id, "APCA-API-SECRET-KEY": self._secret_key}

    def _send(self, call: JsonCall, path: str, body: dict[str, Any] | None = None) -> Any:
        url = _host() + path
        if body is None:
            return call(url, headers=self._headers())
        return call(url, body, headers=self._headers())


def _query(params: dict[str, str]) -> str:
    return "&".join(f"{key}={quote(value, safe='')}" for key, value in params.items() if value)


def _pages_of(payload: Any, page_size: int) -> tuple[list[dict[str, Any]], str]:
    if isinstance(payload, dict):
        raw = payload.get("activities", payload.get("orders", []))
        rows = [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []
        return rows, str(payload.get("next_page_token") or "")
    if isinstance(payload, list):
        rows = [row for row in payload if isinstance(row, dict)]
        cursor = ""
        if len(rows) >= page_size and rows[-1].get("id"):
            cursor = str(rows[-1]["id"])
        return rows, cursor
    return [], ""


def _host() -> str:
    if config.broker_mode() != "paper":
        raise BrokerError("only paper mode exists")
    return PAPER_HOST


def from_secret(
    *, get_json: JsonCall, post_json: JsonCall, patch_json: JsonCall, leverage_enabled: bool
) -> AlpacaBroker:
    """Build a client from the paper secret. The secret is not logged."""
    import secrets_read

    secret = secrets_read.read_json_secret(_SECRET_ID, ("key_id", "secret_key"))
    return AlpacaBroker(
        secret,
        get_json=get_json,
        post_json=post_json,
        patch_json=patch_json,
        leverage_enabled=leverage_enabled,
    )
