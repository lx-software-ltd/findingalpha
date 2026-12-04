"""Fact-sheet ids stay put, and a later date never appears."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from typing import Any
from unittest.mock import patch

import fact_sheet

SCORE = {
    "factors": [
        {"id": "roic", "value": 0.18, "sectorMedian": 0.12, "rank": 4},
        {"id": "fcfMargin", "value": 0.08, "sectorMedian": 0.05, "rank": 9},
    ],
    "groups": {"quality": 0.4, "value": 0.2},
    "composite": 0.7,
    "rank": 12,
    "marketCap": 5_000_000_000,
}
PRICES = {"return1m": 0.02, "return3m": None, "return12m": -0.1, "distance200": 0.05, "volatility252": 0.22}
QUARTERS = [
    {"periodEnd": "2026-12-31", "revenue": 1, "operatingIncome": 1, "freeCashFlow": 1, "netDebt": 1},
    {"periodEnd": "2025-09-30", "revenue": 100, "operatingIncome": 20, "freeCashFlow": 15, "netDebt": 30},
]
FILINGS = [{"form": "10-Q", "date": "2026-12-01"}, {"form": "10-K", "date": "2026-10-01"}]
NEWS = [
    {"date": "2026-12-15", "source": "later", "headline": "After the date", "summary": "no"},
    {"date": "2026-10-20", "source": "wire", "headline": "Before the date", "summary": "yes" * 200},
]


class FactSheetTests(unittest.TestCase):
    def _sheet(self) -> dict:
        return fact_sheet.assemble(
            "AAA",
            "2026-11-01",
            score=SCORE,
            prices=PRICES,
            filings=FILINGS,
            news=NEWS,
            quarters=QUARTERS,
            register_hash="abc123abc123abcd",
        )

    def test_ids_are_unique_and_stable(self) -> None:
        first = self._sheet()
        second = self._sheet()
        ids = [item["id"] for item in first["facts"] + first["prices"] + first["filings"] + first["news"]]
        self.assertEqual(
            ids, [item["id"] for item in second["facts"] + second["prices"] + second["filings"] + second["news"]]
        )
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(first["facts"][0]["id"], "F1")
        self.assertEqual(first["facts"][0]["label"], "fcfMargin")
        self.assertEqual(first["facts"][0]["value"], "8.0%")
        self.assertEqual(first["facts"][1]["value"], "18.0%")
        self.assertEqual(first["prices"][0]["value"], "2.0%")
        self.assertEqual(first["registerHash"], "abc123abc123abcd")

    def test_the_sheet_names_the_sector_and_marks_an_extreme_roic(self) -> None:
        score = {
            **SCORE,
            "sector": "Energy",
            "name": "Example Midstream",
            "universeSize": 80,
            "factors": [
                {"id": "roic", "value": 2.46, "sectorMedian": 0.13, "rank": 16},
                {"id": "fcfMargin", "value": 0.08, "sectorMedian": 0.05, "rank": 9},
            ],
        }
        sheet = fact_sheet.assemble(
            "AAA",
            "2026-11-01",
            score=score,
            prices=PRICES,
            filings=[],
            news=[],
            quarters=[],
            register_hash="abc123abc123abcd",
        )
        self.assertEqual(sheet["sector"], "Energy")
        self.assertEqual(sheet["name"], "Example Midstream")
        self.assertEqual(sheet["universeSize"], 80)
        roic = next(item for item in sheet["facts"] if item["label"] == "roic")
        self.assertEqual(roic["value"], "not meaningful")
        self.assertEqual(roic["rank"], "16")

    def test_nothing_dated_after_the_sheet_date_appears(self) -> None:
        sheet = self._sheet()
        text = str(sheet)
        self.assertNotIn("2026-12-31", text)
        self.assertNotIn("2026-12-01", text)
        self.assertNotIn("2026-12-15", text)
        self.assertNotIn("After the date", text)
        self.assertIn("2025-09-30", text)
        self.assertIn("10-K", text)
        self.assertEqual(sheet["news"][0]["headline"], "Before the date")
        self.assertLessEqual(len(sheet["news"][0]["summary"]), 300)

    def test_the_loader_reads_ranks_prices_quarters_and_windows(self) -> None:
        day = "2026-11-01"
        sessions = [(date(2025, 1, 2) + timedelta(days=index)).isoformat() for index in range(400)]
        universe = [
            {
                "symbol": "AAA",
                "sector": "Tech",
                "name": "Example Tech",
                "cik": "1",
                "factors": {"roic": 0.2, "fcfMargin": 0.1},
                "composite": 0.5,
                "rank": 1,
                "marketCap": 5_000_000_000,
            },
            {
                "symbol": "BBB",
                "sector": "Tech",
                "factors": {"roic": 0.1, "fcfMargin": 0.4},
                "composite": 0.2,
                "rank": 2,
            },
        ]
        files: dict[str, object] = {
            "screens/date=2026-10-31/scores.jsonl.gz": universe,
            "news/symbol=AAA/date=2026-10-20.jsonl.gz": [
                {"createdAt": "2026-10-20T00:00:00Z", "source": "wire", "headline": "Inside", "summary": "yes"}
            ],
            "news/symbol=AAA/date=2026-09-01.jsonl.gz": [
                {"createdAt": "2026-09-01T00:00:00Z", "source": "wire", "headline": "Too old", "summary": "no"}
            ],
            "filings/date=2026-10-15/index.jsonl.gz": [{"form": "10-Q", "cik": "1"}],
            "filings/date=2026-07-01/index.jsonl.gz": [{"form": "8-K", "cik": "1"}],
            "fundamentals/pit/cik=0000000001/facts.jsonl.gz": [
                {
                    "kind": "flow",
                    "field": "revenue",
                    "start": "2026-07-01",
                    "end": "2026-09-30",
                    "filed": "2026-10-15",
                    "value": 100,
                },
                {
                    "kind": "flow",
                    "field": "operatingCashFlow",
                    "start": "2026-07-01",
                    "end": "2026-09-30",
                    "filed": "2026-10-15",
                    "value": 40,
                },
                {
                    "kind": "flow",
                    "field": "capex",
                    "start": "2026-07-01",
                    "end": "2026-09-30",
                    "filed": "2026-10-15",
                    "value": 10,
                },
                {
                    "kind": "flow",
                    "field": "operatingCashFlow",
                    "start": "2026-01-01",
                    "end": "2026-06-30",
                    "filed": "2026-07-20",
                    "value": 25,
                },
                {
                    "kind": "flow",
                    "field": "capex",
                    "start": "2026-01-01",
                    "end": "2026-06-30",
                    "filed": "2026-07-20",
                    "value": 5,
                },
                {
                    "kind": "flow",
                    "field": "operatingCashFlow",
                    "start": "2026-01-01",
                    "end": "2026-03-31",
                    "filed": "2026-04-20",
                    "value": 10,
                },
                {
                    "kind": "flow",
                    "field": "capex",
                    "start": "2026-01-01",
                    "end": "2026-03-31",
                    "filed": "2026-04-20",
                    "value": 2,
                },
                {
                    "kind": "flow",
                    "field": "revenue",
                    "start": "2026-04-01",
                    "end": "2026-06-30",
                    "filed": "2026-07-20",
                    "value": 80,
                },
                {
                    "kind": "stock",
                    "field": "cash",
                    "start": "2026-07-01",
                    "end": "2026-09-30",
                    "filed": "2026-10-15",
                    "value": 5,
                },
            ],
        }

        def exists(_bucket: str, key: str, **_kwargs: object) -> bool:
            return key in files

        def list_keys(_bucket: str, prefix: str, **_kwargs: object) -> list[str]:
            return [key for key in files if key.startswith(prefix)]

        def get_jsonl(_bucket: str, key: str, **_kwargs: object) -> list[object]:
            payload = files[key]
            return payload if isinstance(payload, list) else []

        def closes(_bucket: str, _day: str, listed: list[str], **_kwargs: object):
            bars = [{"date": item, "close": 100.0 + index} for index, item in enumerate(listed)]
            return listed, {"AAA": bars}

        with (
            patch("store.query_gsi1", return_value=[{"asOf": "2026-10-31"}, {"asOf": "2026-11-08"}]),
            patch("store.get", return_value={"registerHash": "abc123abc123abcd"}),
            patch("s3io.exists", exists),
            patch("s3io.list_keys", list_keys),
            patch("s3io.get_jsonl_gz", get_jsonl),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("market_files.sessions", return_value=sessions),
            patch("market_files.closes_for_screen", closes),
        ):
            sheet = fact_sheet.build("AAA", day)
        roic = next(item for item in sheet["facts"] if item["label"] == "roic")
        self.assertEqual(roic["sectorMedian"], "15.0%")
        self.assertEqual(roic["rank"], "1")
        self.assertEqual(sheet["sector"], "Tech")
        self.assertEqual(sheet["name"], "Example Tech")
        self.assertEqual(sheet["universeSize"], 2)
        self.assertTrue(
            any(item["label"] == "Free cash flow 2026-06-30" and item["value"] == "$12.00" for item in sheet["facts"])
        )
        self.assertTrue(
            any(item["label"] == "Free cash flow 2026-09-30" and item["value"] == "$30.00" for item in sheet["facts"])
        )
        self.assertNotEqual(sheet["prices"][0]["value"], "unknown")
        self.assertTrue(any(item["label"].startswith("Revenue 2026-09-30") for item in sheet["facts"]))
        self.assertEqual(sheet["news"][0]["headline"], "Inside")
        self.assertEqual([item["form"] for item in sheet["filings"]], ["10-Q"])
        self.assertEqual(sheet["registerHash"], "abc123abc123abcd")
        change = next(item for item in sheet["facts"] if item["label"] == "Revenue vs a year earlier")
        self.assertEqual(change["value"], "unknown")

    def test_an_8k_with_item_2_02_is_labelled_results(self) -> None:
        filings: list[dict[str, Any]] = [
            {"form": "8-K", "date": "2026-10-20", "items": ["2.02", "9.01"]},
            {"form": "8-K", "date": "2026-10-21"},
            {"form": "8-K/A", "date": "2026-10-22", "items": ["2.02"]},
        ]
        sheet = fact_sheet.assemble(
            "AAA",
            "2026-11-01",
            score=SCORE,
            prices=PRICES,
            filings=filings,
            news=[],
            quarters=[],
            register_hash="abc123abc123abcd",
        )
        self.assertEqual([item["form"] for item in sheet["filings"]], ["8-K, results", "8-K", "8-K/A, results"])

    def test_the_sheet_states_the_change_from_a_year_earlier(self) -> None:
        quarters = [
            {"periodEnd": "2024-06-30", "revenue": 100, "operatingIncome": 40},
            {"periodEnd": "2024-09-30", "revenue": 100, "operatingIncome": 40},
            {"periodEnd": "2025-06-30", "revenue": 90, "operatingIncome": 20},
            {"periodEnd": "2025-09-30", "revenue": 80, "operatingIncome": 10},
            {"periodEnd": "2025-12-31", "revenue": 50, "operatingIncome": -5},
        ]
        sheet = fact_sheet.assemble(
            "AAA",
            "2026-11-01",
            score=SCORE,
            prices=PRICES,
            filings=[],
            news=[],
            quarters=quarters,
            register_hash="abc123abc123abcd",
        )
        facts = {item["label"]: item["value"] for item in sheet["facts"]}
        self.assertEqual(facts["Revenue vs a year earlier"], "-15.0%")
        self.assertEqual(facts["Operating income vs a year earlier"], "-62.5%")

    def test_a_year_change_needs_two_quarters_and_a_positive_base(self) -> None:
        one = [{"periodEnd": "2025-09-30", "revenue": 10, "operatingIncome": 1}]
        losses = [
            {"periodEnd": "2024-06-30", "revenue": 10, "operatingIncome": -4},
            {"periodEnd": "2024-09-30", "revenue": 10, "operatingIncome": -4},
            {"periodEnd": "2025-06-30", "revenue": 8, "operatingIncome": -1},
            {"periodEnd": "2025-09-30", "revenue": 8, "operatingIncome": -1},
        ]
        self.assertIsNone(fact_sheet._year_change(one, "revenue"))
        self.assertIsNone(fact_sheet._year_change(losses, "operatingIncome"))
        self.assertAlmostEqual(fact_sheet._year_change(losses, "revenue") or 0, -0.2)

    def test_a_cache_reads_prices_once_for_the_day(self) -> None:
        calls = {"bars": 0}

        def closes(*_args: object, **_kwargs: object) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
            calls["bars"] += 1
            return ["2026-11-01"], {"AAA": [{"date": "2026-11-01", "close": 10.0}]}

        universe = [
            {"symbol": "AAA", "sector": "Tech", "cik": "1", "factors": {"roic": 0.2}, "rank": 1, "marketCap": 1}
        ]
        files: dict[str, Any] = {"screens/date=2026-11-01/scores.jsonl.gz": universe}

        def exists(_bucket: str, key: str, **_kwargs: object) -> bool:
            return key in files

        def list_keys(_bucket: str, prefix: str, **_kwargs: object) -> list[str]:
            return [key for key in files if key.startswith(prefix)]

        def get_jsonl(_bucket: str, key: str, **_kwargs: object) -> list[Any]:
            payload = files[key]
            return list(payload) if isinstance(payload, list) else []

        cache: dict[str, object] = {}
        with (
            patch("store.query_gsi1", return_value=[{"asOf": "2026-11-01"}]),
            patch("store.get", return_value={"registerHash": "abc123abc123abcd"}),
            patch("s3io.exists", exists),
            patch("s3io.list_keys", list_keys),
            patch("s3io.get_jsonl_gz", get_jsonl),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("market_files.sessions", return_value=["2026-11-01"]),
            patch("market_files.closes_for_screen", closes),
        ):
            fact_sheet.build("AAA", "2026-11-01", cache=cache)
            fact_sheet.build("BBB", "2026-11-01", cache=cache)
        self.assertEqual(calls["bars"], 1)

    def test_the_shared_cache_keeps_one_day(self) -> None:
        fact_sheet._SHARED.clear()
        fact_sheet.shared_cache("2026-11-01")["kept"] = 1
        self.assertEqual(fact_sheet.shared_cache("2026-11-01")["kept"], 1)
        self.assertEqual(fact_sheet.shared_cache("2026-11-02"), {})
        fact_sheet._SHARED.clear()
