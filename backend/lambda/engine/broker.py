"""The broker the rest of the engine talks to. Paper only."""

from __future__ import annotations

from typing import Any


class BrokerError(Exception):
    """The broker refused the call, or this build has no live mode."""


class FakeBroker:
    """An in-memory broker. Tests use this instead of Alpaca."""

    def __init__(self) -> None:
        self.account_row: dict[str, Any] = {
            "equity": "1000",
            "cash": "1000",
            "buying_power": "1000",
            "status": "ACTIVE",
        }
        self.position_rows: list[dict[str, Any]] = []
        self.clock_row: dict[str, Any] = {"is_open": True, "timestamp": "2026-12-04T15:00:00Z"}
        self.orders: list[dict[str, Any]] = []
        self.activities: list[dict[str, Any]] = []
        self.configured: dict[str, Any] = {}
        self.submitted: list[dict[str, Any]] = []
        self.reject_reason = ""

    def account(self) -> dict[str, Any]:
        return dict(self.account_row)

    def positions(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.position_rows]

    def clock(self) -> dict[str, Any]:
        return dict(self.clock_row)

    def submit_order(self, order: dict[str, Any]) -> dict[str, Any]:
        if self.reject_reason:
            raise BrokerError(self.reject_reason)
        existing = self.order_by_client_id(str(order["client_order_id"]))
        if existing is not None:
            return existing
        stored = {
            "id": f"broker-{len(self.orders) + 1}",
            "client_order_id": order["client_order_id"],
            "symbol": order["symbol"],
            "side": order["side"],
            "qty": str(int(order["qty"])),
            "type": "market",
            "time_in_force": "day",
            "status": "accepted",
        }
        self.orders.append(stored)
        self.submitted.append(dict(stored))
        return dict(stored)

    def order_by_client_id(self, order_id: str) -> dict[str, Any] | None:
        for row in self.orders:
            if row["client_order_id"] == order_id:
                return dict(row)
        return None

    def orders_since(self, iso: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.orders if str(row.get("submitted_at") or iso) >= iso]

    def activities_since(self, iso: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.activities if str(row.get("transaction_time") or iso) >= iso]

    def configure(self) -> dict[str, Any]:
        self.configured = {"no_shorting": True}
        return dict(self.configured)
