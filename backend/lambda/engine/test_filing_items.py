"""8-K item codes are stored. A lookup that fails leaves the row unchanged."""

from __future__ import annotations

import unittest

import filing_items

CIK = "0000000001"
PATH = "edgar/data/1/0000000001-24-000008.txt"


def _submissions(items: str) -> dict:
    return {"filings": {"recent": {"accessionNumber": ["0000000001-24-000008"], "items": [items]}}}


class FilingItemTests(unittest.TestCase):
    def test_an_8k_keeps_item_codes_and_a_10q_is_not_looked_up(self) -> None:
        asked: list[str] = []

        def fetch(cik: str) -> dict:
            asked.append(cik)
            return _submissions("2.02,9.01")

        rows = [
            {"cik": CIK, "form": "8-K", "path": PATH},
            {"cik": CIK, "form": "10-Q", "path": "edgar/data/1/0000000001-24-000009.txt"},
        ]
        filing_items.attach(rows, fetch)
        self.assertEqual(asked, [CIK])
        self.assertEqual(rows[0]["items"], ["2.02", "9.01"])
        self.assertNotIn("items", rows[1])
        self.assertTrue(filing_items.results_release(rows[0]))

    def test_a_failed_lookup_leaves_the_row(self) -> None:
        def fetch(_cik: str) -> dict:
            raise TimeoutError("down")

        rows = [{"cik": CIK, "form": "8-K", "path": PATH}]
        filing_items.attach(rows, fetch)
        self.assertNotIn("items", rows[0])
        self.assertFalse(filing_items.results_release(rows[0]))
        plain = {"form": "8-K"}
        self.assertFalse(filing_items.results_release(plain))


if __name__ == "__main__":
    unittest.main()
