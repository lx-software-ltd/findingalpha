"""Fact-sheet ids stay put, and a later date never appears."""

from __future__ import annotations

import unittest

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
