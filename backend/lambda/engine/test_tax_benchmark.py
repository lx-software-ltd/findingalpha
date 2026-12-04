"""Estate tax uses the credit on the exemption. Indexes start at 100."""

from __future__ import annotations

import unittest
from decimal import Decimal

import benchmark
import tax

REGISTER = {
    "tax": {
        "dividendWithholdingRate": "0.30",
        "estate": {
            "exemptionUsd": 60000,
            "creditUsd": 13000,
            "brackets": [
                {"over": 0, "notOver": 10000, "base": 0, "rate": "0.18"},
                {"over": 10000, "notOver": 20000, "base": 1800, "rate": "0.20"},
                {"over": 20000, "notOver": 40000, "base": 3800, "rate": "0.22"},
                {"over": 40000, "notOver": 60000, "base": 8200, "rate": "0.24"},
                {"over": 60000, "notOver": 80000, "base": 13000, "rate": "0.26"},
                {"over": 80000, "notOver": 100000, "base": 18200, "rate": "0.28"},
                {"over": 100000, "notOver": None, "base": 23800, "rate": "0.30"},
            ],
        },
    }
}


class TaxBenchmarkTest(unittest.TestCase):
    def test_withholding_is_the_register_rate(self) -> None:
        self.assertEqual(tax.withholding("10", REGISTER), Decimal("3.0"))

    def test_the_exemption_itself_has_no_exposure(self) -> None:
        self.assertEqual(tax.estate_exposure("60000", REGISTER), Decimal("0"))

    def test_one_hundred_thousand_uses_the_credit(self) -> None:
        # Table A on 100,000 is 23,800. The credit on 60,000 is 13,000.
        self.assertEqual(tax.estate_exposure("100000", REGISTER), Decimal("10800"))

    def test_indexes_start_together_and_keep_seventy_percent_of_the_dividend(self) -> None:
        spy = [
            {"date": "2026-12-04", "close": "100", "dividend": "0"},
            {"date": "2026-12-05", "close": "100", "dividend": "1"},
        ]
        bil = [{"date": "2026-12-04", "close": "10"}, {"date": "2026-12-05", "close": "10"}]
        rows = benchmark.indexes(spy, bil)
        self.assertEqual(rows[0]["gross"], "100")
        self.assertEqual(Decimal(rows[1]["gross"]), Decimal("101"))
        self.assertEqual(Decimal(rows[1]["net"]), Decimal("100.7"))
        self.assertEqual(rows[1]["cash"], "100")


if __name__ == "__main__":
    unittest.main()
