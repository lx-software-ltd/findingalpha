"""Reconcile against a fake broker."""

from __future__ import annotations

import unittest
from decimal import Decimal

import ledger
import reconcile
from broker import FakeBroker
from memory_records import MemoryRecords

REGISTER = {"tax": {"dividendWithholdingRate": "0.30"}, "leverage": {"marginRateAnnual": "0"}}


def _ready(cash: str = "980", qty: str = "2") -> tuple[FakeBroker, MemoryRecords]:
    records = MemoryRecords()
    ledger.open_account({"equity": "1000"}, records, "2026-12-03")
    broker = FakeBroker()
    broker.account_row = {"equity": "1000", "cash": cash}
    broker.position_rows = [{"symbol": "AAA", "qty": qty, "side": "long"}]
    broker.activities = [
        {
            "id": "fill-1",
            "activity_type": "FILL",
            "side": "buy",
            "qty": "2",
            "price": "10",
            "symbol": "AAA",
            "transaction_time": "2026-12-04T15:00:00Z",
            "order_id": "order-1",
        }
    ]
    return broker, records


class ReconcileTest(unittest.TestCase):
    def test_a_clean_run(self) -> None:
        broker, records = _ready()
        result = reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04"])
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(ledger.positions(records)["AAA"], Decimal("2"))

    def test_a_quantity_difference(self) -> None:
        broker, records = _ready(qty="3")
        result = reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04"])
        self.assertEqual(result["status"], "failed_mismatch")
        self.assertIn("quantity:AAA", result["differences"])

    def test_a_cash_difference(self) -> None:
        broker, records = _ready(cash="900")
        result = reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04"])
        self.assertIn("cash", result["differences"])

    def test_a_late_fill_is_booked_once(self) -> None:
        broker, records = _ready()
        reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04"])
        broker.activities.append(
            {
                "id": "fill-late",
                "activity_type": "FILL",
                "side": "buy",
                "qty": "1",
                "price": "10",
                "symbol": "AAA",
                "transaction_time": "2026-12-05T15:00:00Z",
                "order_id": "order-1",
            }
        )
        broker.position_rows = [{"symbol": "AAA", "qty": "3", "side": "long"}]
        broker.account_row["cash"] = "970"
        reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-05"])
        reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-05"])
        self.assertEqual(ledger.positions(records)["AAA"], Decimal("3"))
        self.assertEqual(len([item for item in records.query_pk(ledger.PK, "LEDGER#") if item["id"] == "fill-late"]), 1)

    def test_two_partials_become_two_rows(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-03")
        broker = FakeBroker()
        broker.account_row = {"cash": "980"}
        broker.position_rows = [{"symbol": "AAA", "qty": "2"}]
        broker.activities = [
            {
                "id": f"part-{index}",
                "activity_type": "FILL",
                "side": "buy",
                "qty": "1",
                "price": "10",
                "symbol": "AAA",
                "transaction_time": "2026-12-04T15:00:00Z",
                "order_id": "order-1",
            }
            for index in (1, 2)
        ]
        reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04"])
        fills = [item for item in records.query_pk(ledger.PK, "LEDGER#") if item["type"] == "buy"]
        self.assertEqual(len(fills), 2)

    def test_a_dividend_uses_the_shares_held_before_the_ex_date(self) -> None:
        broker, records = _ready()
        dividends = [
            {"symbol": "AAA", "exDate": "2026-12-04", "cashPerShare": "1"},
            {"symbol": "AAA", "exDate": "2026-12-06", "cashPerShare": "1"},
        ]
        reconcile.run(broker, records, REGISTER, {"AAA": "10"}, dates=["2026-12-04", "2026-12-06"], dividends=dividends)
        booked = [item for item in records.query_pk(ledger.PK, "LEDGER#") if item["type"] == "dividend"]
        by_day = {item["ts"]: item["quantity"] for item in booked}
        self.assertEqual(by_day, {"2026-12-06": "2"})


if __name__ == "__main__":
    unittest.main()
