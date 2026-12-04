"""The scheduled cycle reads the books instead of failing closed as a stub."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import cycle_load
import ledger
import trading_jobs
from broker import FakeBroker
from memory_records import MemoryRecords

REGISTER = {
    "portfolio": {
        "maxPositionWeightHard": 0.10,
        "maxPositionWeightAtBuy": 0.08,
        "cashBufferWeight": 0.02,
    },
    "execution": {"maxOrderWeight": 0.12, "maxOrdersPerDay": 40, "holdExpiresAfterSessions": 5},
    "leverage": {
        "hardCap": 1.5,
        "levels": [1.0, 1.25, 1.5],
        "stepUp": {"maxBenchmarkVolatility20": 0.15, "maxPortfolioDrawdown": 0.05},
        "stepDown": {"toOneAtPortfolioDrawdown": 0.10, "toOneAtBenchmarkVolatility20": 0.25},
        "trimWhenAboveLevelBy": 0.05,
        "haltBuysAtPortfolioDrawdown": 0.20,
        "marginRateAnnual": "0",
    },
    "exits": {"reviewAtLossFromCost": 0.25, "maxSingleNameDebatesPerDay": 3},
    "tax": {"dividendWithholdingRate": "0.30"},
}


class CycleLoadTest(unittest.TestCase):
    def test_reconcile_skips_until_the_book_is_open_and_then_runs(self) -> None:
        empty = cycle_load.reconcile_call(records=MemoryRecords(), broker=FakeBroker(), register=REGISTER, prices={})
        self.assertEqual(empty["status"], "skipped_no_book")
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-03")
        broker = FakeBroker()
        broker.account_row = {"equity": "1000", "cash": "1000"}
        spec = cycle_load.reconcile_call(
            records=records,
            broker=broker,
            register=REGISTER,
            prices={},
            today=date(2026, 12, 4),
            dividends=[],
        )
        with patch("cycle_load.reconcile_call", return_value=spec):
            ran = trading_jobs.reconcile({}, None)
        self.assertEqual(ran["status"], "succeeded")

    def test_the_daily_check_runs_on_a_quiet_open_book(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-03")
        records.put({"pk": "JOB#reconcile", "sk": "RUN#2026-12-04T00:00:00.000Z", "status": "succeeded"})
        spec = cycle_load.daily_call(
            records=records,
            register=REGISTER,
            prices={"AAA": "10"},
            today=date(2026, 12, 4),
            theses=[{"symbol": "AAA", "status": "active", "killCriteria": []}],
            market={"last": 120.0, "sma50": 110.0, "sma200": 100.0, "volatility20": 0.1},
            leverage_enabled=False,
            committee_enabled=False,
        )
        self.assertEqual(spec["positions"], {})
        self.assertEqual(spec["equity"], Decimal("1000"))
        import daily_check

        ran = daily_check.run(
            spec["date"], **{key: value for key, value in spec.items() if key not in {"date", "today"}}
        )
        self.assertEqual(ran["status"], "succeeded")
        self.assertEqual(ran["intents"], [])


if __name__ == "__main__":
    unittest.main()
