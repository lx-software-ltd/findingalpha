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

    def test_a_bad_dividend_file_is_skipped_and_the_next_day_is_kept(self) -> None:
        def rows(_bucket: str, key: str) -> list[dict[str, str]]:
            if key.endswith("date=2026-12-03/actions.jsonl.gz"):
                raise OSError("unreadable")
            return [
                {"type": "cash_dividend", "symbol": "AAA", "exDate": "2026-12-04", "cashPerShare": "0.10"},
                {"type": "split", "symbol": "AAA"},
                {"type": "cash_dividend", "symbol": "", "cashPerShare": "1"},
            ]

        with (
            patch("config.data_bucket_name", return_value="bucket"),
            patch("s3io.exists", return_value=True),
            patch("s3io.get_jsonl_gz", side_effect=rows),
        ):
            found = cycle_load._dividends(["2026-12-03", "2026-12-04"])
        self.assertEqual(found, [{"symbol": "AAA", "exDate": "2026-12-04", "cashPerShare": "0.10"}])

    def test_closes_stop_at_the_newest_file_before_today(self) -> None:
        sessions = ["2026-12-03", "2026-12-04", "2026-12-31"]

        def exists(_bucket: str, key: str, client: object = None) -> bool:
            del client
            return "date=2026-12-03/" in key

        with (
            patch.object(cycle_load, "_today", return_value=date(2026, 12, 5)),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("market_files.sessions", return_value=sessions),
            patch("s3io.exists", side_effect=exists),
            patch("market_files.raw_closes", return_value={"AAA": 10.0}) as raw,
        ):
            closes, newest, previous = cycle_load._closes()
        self.assertEqual(closes, {"AAA": 10.0})
        self.assertEqual(newest, "2026-12-03")
        self.assertEqual(previous, "2026-12-04")
        self.assertLess(newest, previous)
        raw.assert_called_once()

    def test_closes_use_todays_file_when_it_is_already_stored(self) -> None:
        sessions = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-31"]

        def exists(_bucket: str, key: str, client: object = None) -> bool:
            del client
            return "date=2026-12-07/" in key or "date=2026-12-04/" in key

        with (
            patch.object(cycle_load, "_today", return_value=date(2026, 12, 7)),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("market_files.sessions", return_value=sessions),
            patch("s3io.exists", side_effect=exists),
            patch("market_files.raw_closes", return_value={"AAA": 10.0}) as raw,
        ):
            _closes, newest, previous = cycle_load._closes()
        self.assertEqual(newest, "2026-12-07")
        self.assertEqual(previous, "2026-12-07")
        raw.assert_called_once()

    def test_one_failed_fact_leaves_the_others(self) -> None:
        records = MemoryRecords()

        def snapshots(_symbols: set[str]) -> dict[str, dict[str, str]]:
            raise OSError("snapshots")

        with (
            patch("cycle_data.factor_snapshots", side_effect=snapshots),
            patch("cycle_data.filing_counts", return_value={"AAA": 1}),
            patch("cycle_data.news_counts", return_value={"AAA": 2}),
            patch("cycle_data.average_costs", return_value={"AAA": Decimal("8")}),
            patch("cycle_data.market") as market,
        ):
            facts = cycle_load._daily_facts(records, {"AAA"}, "2026-12-07", leverage_enabled=False)
        self.assertEqual(facts["snapshots"], {})
        self.assertEqual(facts["filings"], {"AAA": 1})
        self.assertEqual(facts["news"], {"AAA": 2})
        self.assertEqual(facts["costs"], {"AAA": Decimal("8")})
        self.assertIsNone(facts["market"])
        market.assert_not_called()

    def test_interest_uses_the_debit_on_that_date(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-01T00:00:00Z")
        ledger.book_fills(
            [
                {
                    "activity_type": "FILL",
                    "id": "fill-1",
                    "qty": "200",
                    "price": "10",
                    "side": "buy",
                    "symbol": "AAA",
                    "transaction_time": "2026-12-03T15:00:00Z",
                }
            ],
            records,
        )
        debits = cycle_load._borrowed(records, ["2026-12-02", "2026-12-03"])
        self.assertEqual(debits["2026-12-02"], 0)
        self.assertEqual(debits["2026-12-03"], 1000)

    def test_average_cost_restarts_after_a_full_sale(self) -> None:
        import cycle_data

        records = MemoryRecords()
        for entry in (
            ("b1", "buy", "10", "10", "2026-12-01T15:00:00Z"),
            ("s1", "sell", "10", "12", "2026-12-02T15:00:00Z"),
            ("b2", "buy", "4", "20", "2026-12-03T15:00:00Z"),
        ):
            entry_id, side, quantity, price, stamp = entry
            ledger.book_fills(
                [
                    {
                        "activity_type": "FILL",
                        "id": entry_id,
                        "qty": quantity,
                        "price": price,
                        "side": side,
                        "symbol": "AAA",
                        "transaction_time": stamp,
                    }
                ],
                records,
            )
        self.assertEqual(cycle_data.average_costs(records)["AAA"], Decimal("20"))


if __name__ == "__main__":
    unittest.main()
