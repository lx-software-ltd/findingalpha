"""Recorded Alpaca responses. No live call."""

from __future__ import annotations

import logging
import os
import unittest
from typing import Any

import broker_alpaca
from broker import BrokerError
from http_client import HttpStatusError

SECRET = {"key_id": "key-do-not-log", "secret_key": "secret-do-not-log"}


class _Http:
    def __init__(self, routes: dict[tuple[str, str], Any]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def get(self, url: str, headers: dict[str, str] | None = None, **_kwargs: Any) -> Any:
        del headers
        self.calls.append(("GET", url, None))
        return self._answer("GET", url)

    def post(self, url: str, body: dict[str, Any], headers: dict[str, str] | None = None, **_kwargs: Any) -> Any:
        del headers
        self.calls.append(("POST", url, body))
        return self._answer("POST", url)

    def patch(self, url: str, body: dict[str, Any], headers: dict[str, str] | None = None, **_kwargs: Any) -> Any:
        del headers
        self.calls.append(("PATCH", url, body))
        return self._answer("PATCH", url)

    def _answer(self, method: str, url: str) -> Any:
        path = url.split(".markets", 1)[-1]
        found = self.routes[(method, path)]
        if isinstance(found, Exception):
            raise found
        return found


def _broker(http: _Http, *, leverage: bool = False) -> broker_alpaca.AlpacaBroker:
    return broker_alpaca.AlpacaBroker(
        SECRET, get_json=http.get, post_json=http.post, patch_json=http.patch, leverage_enabled=leverage
    )


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class AlpacaBrokerTest(unittest.TestCase):
    def test_submit_sends_only_the_paper_fields(self) -> None:
        http = _Http(
            {
                ("GET", "/v2/assets/SPY"): {"class": "us_equity"},
                ("POST", "/v2/orders"): {"id": "1", "status": "accepted"},
            }
        )
        _broker(http).submit_order({"symbol": "SPY", "qty": 1, "side": "buy", "client_order_id": "order-1"})
        body = http.calls[1][2] or {}
        self.assertEqual(set(body), {"symbol", "qty", "side", "type", "time_in_force", "client_order_id"})
        self.assertEqual(body["type"], "market")
        self.assertTrue(http.calls[0][1].startswith(broker_alpaca.PAPER_HOST))

    def test_anything_other_than_paper_is_refused(self) -> None:
        previous = os.environ.get("BROKER_MODE")
        os.environ["BROKER_MODE"] = "live"
        try:
            with self.assertRaises(BrokerError):
                _broker(_Http({})).account()
        finally:
            if previous is None:
                os.environ.pop("BROKER_MODE", None)
            else:
                os.environ["BROKER_MODE"] = previous

    def test_a_duplicate_client_id_returns_the_existing_order(self) -> None:
        http = _Http(
            {
                ("GET", "/v2/assets/SPY"): {"class": "us_equity"},
                ("POST", "/v2/orders"): HttpStatusError(422, '{"message":"duplicate"}'),
                ("GET", "/v2/orders:by_client_order_id?client_order_id=order-1"): {
                    "id": "existing",
                    "status": "accepted",
                },
            }
        )
        found = _broker(http).submit_order({"symbol": "SPY", "qty": 1, "side": "buy", "client_order_id": "order-1"})
        self.assertEqual(found["id"], "existing")

    def test_a_rejected_order_keeps_the_broker_reason(self) -> None:
        http = _Http(
            {
                ("GET", "/v2/assets/SPY"): {"class": "us_equity"},
                ("POST", "/v2/orders"): HttpStatusError(403, '{"message":"insufficient buying power"}'),
            }
        )
        with self.assertRaises(BrokerError) as raised:
            _broker(http).submit_order({"symbol": "SPY", "qty": 1, "side": "buy", "client_order_id": "order-1"})
        self.assertIn("insufficient buying power", str(raised.exception))

    def test_a_non_equity_is_refused(self) -> None:
        http = _Http({("GET", "/v2/assets/BTCUSD"): {"class": "crypto"}})
        with self.assertRaises(BrokerError):
            _broker(http).submit_order({"symbol": "BTCUSD", "qty": 1, "side": "buy", "client_order_id": "order-1"})

    def test_configure_turns_shorting_off_and_drops_the_multiplier(self) -> None:
        http = _Http({("PATCH", "/v2/account/configurations"): {"no_shorting": True}})
        _broker(http, leverage=False).configure()
        self.assertEqual(http.calls[0][2], {"no_shorting": True, "max_margin_multiplier": "1"})

    def test_a_missing_legacy_clock_uses_the_core_phase(self) -> None:
        http = _Http(
            {
                ("GET", "/v2/clock"): HttpStatusError(404, "{}"),
                ("GET", "/v3/clock?markets=XNYS"): {"clocks": [{"phase": "core", "timestamp": "2026-12-04T15:00:00Z"}]},
            }
        )
        self.assertTrue(_broker(http).clock()["is_open"])

    def test_a_symbol_and_the_activity_pages_are_encoded(self) -> None:
        http = _Http(
            {
                ("GET", "/v2/assets/BRK%2FA"): {"class": "us_equity"},
                ("POST", "/v2/orders"): {"id": "1", "status": "accepted"},
                ("GET", "/v2/orders:by_client_order_id?client_order_id=order%201"): {"id": "1"},
                (
                    "GET",
                    "/v2/account/activities?after=2026-01-01T00%3A00%3A00Z&page_size=100",
                ): {"activities": [{"id": "a"}], "next_page_token": "next"},
                (
                    "GET",
                    "/v2/account/activities?after=2026-01-01T00%3A00%3A00Z&page_size=100&page_token=next",
                ): {"activities": [{"id": "b"}]},
            }
        )
        broker = _broker(http)
        broker.submit_order({"symbol": "BRK/A", "qty": 1, "side": "buy", "client_order_id": "order 1"})
        self.assertIn("/v2/assets/BRK%2FA", http.calls[0][1])
        self.assertEqual(broker.order_by_client_id("order 1")["id"], "1")
        rows = broker.activities_since("2026-01-01T00:00:00Z")
        self.assertEqual([row["id"] for row in rows], ["a", "b"])

    def test_the_key_is_not_logged_or_shown(self) -> None:
        http = _Http({("GET", "/v2/account"): {"equity": "1"}})
        handler = _Capture()
        logger = logging.getLogger("broker_alpaca")
        logger.addHandler(handler)
        broker = _broker(http)
        try:
            broker.account()
        finally:
            logger.removeHandler(handler)
        dumped = " ".join(record.getMessage() for record in handler.records)
        self.assertNotIn(SECRET["secret_key"], dumped)
        self.assertNotIn(SECRET["secret_key"], repr(broker))


if __name__ == "__main__":
    unittest.main()
