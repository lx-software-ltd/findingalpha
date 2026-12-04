"""A hand-worked week, partial fills, and synthetic cash."""

from __future__ import annotations

import unittest
from decimal import Decimal

import ledger
from memory_records import MemoryRecords

REGISTER = {"tax": {"dividendWithholdingRate": "0.30"}, "leverage": {"marginRateAnnual": "0.065"}}


class LedgerTest(unittest.TestCase):
    def test_a_week_matches_to_the_cent(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-04")
        ledger.book_fills(
            [
                {
                    "id": "fill-1",
                    "activity_type": "FILL",
                    "side": "buy",
                    "qty": "2",
                    "price": "10",
                    "symbol": "AAA",
                    "transaction_time": "2026-12-04",
                    "order_id": "order-1",
                }
            ],
            records,
        )
        ledger.book_dividends(
            "2026-12-05", {"AAA": Decimal("2")}, [{"symbol": "AAA", "cashPerShare": "1"}], REGISTER, records
        )
        # A 360 debit charged Friday, Saturday and Sunday. Unpaid interest stays in the next debit.
        debit = Decimal("360")
        for date in ("2026-12-04", "2026-12-05", "2026-12-06"):
            ledger.book_interest(date, debit, REGISTER, records)
            debit += debit * Decimal("0.065") / Decimal("360")
        ledger.book_fills(
            [
                {
                    "id": "fill-2",
                    "activity_type": "FILL",
                    "side": "sell",
                    "qty": "2",
                    "price": "11",
                    "symbol": "AAA",
                    "transaction_time": "2026-12-07",
                    "order_id": "order-1",
                }
            ],
            records,
        )
        self.assertEqual(ledger.positions(records), {})
        self.assertEqual(ledger.cash_real(records), Decimal("1002"))
        interest = sum(
            Decimal("360")
            * (Decimal("1") + Decimal("0.065") / Decimal("360")) ** day
            * Decimal("0.065")
            / Decimal("360")
            for day in range(3)
        )
        synthetic = Decimal("2") - Decimal("0.60") - interest
        self.assertEqual(ledger.cash_synthetic(records), synthetic)
        self.assertEqual(ledger.equity({}, records), Decimal("1002") + synthetic)

    def test_the_same_fill_twice_changes_nothing(self) -> None:
        records = MemoryRecords()
        activity = {"id": "fill-1", "activity_type": "FILL", "side": "buy", "qty": "1", "price": "5", "symbol": "AAA"}
        ledger.book_fills([activity], records)
        ledger.book_fills([activity], records)
        self.assertEqual(len(records.query_pk(ledger.PK, "LEDGER#")), 1)

    def test_two_partials_both_post(self) -> None:
        records = MemoryRecords()
        fills = [
            {
                "id": f"fill-{index}",
                "activity_type": "FILL",
                "side": "buy",
                "qty": "1",
                "price": "5",
                "symbol": "AAA",
                "order_id": "same",
            }
            for index in (1, 2)
        ]
        ledger.book_fills(fills, records)
        self.assertEqual(ledger.positions(records)["AAA"], Decimal("2"))

    def test_synthetic_entries_stay_out_of_real_cash(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "100"}, records, "2026-12-04")
        ledger.book_running_cost("2026-12", "3.25", records, "2026-12-31")
        self.assertEqual(ledger.cash_real(records), Decimal("100"))
        self.assertEqual(ledger.cash_synthetic(records), Decimal("-3.25"))

    def test_opening_twice_does_not_add_capital(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "100"}, records, "2026-12-04")
        ledger.open_account({"equity": "500"}, records, "2026-12-05")
        self.assertEqual(ledger.cash_real(records), Decimal("100"))


if __name__ == "__main__":
    unittest.main()
