"""Breaker reset reads a JSON body and the stored cause."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import breakers
import brief
import ledger
import portfolio_api
from memory_records import MemoryRecords


def _event(path: str, body: str) -> dict:
    return {
        "requestContext": {
            "http": {"method": "POST", "path": path},
            "authorizer": {"jwt": {"claims": {"sub": "owner"}}},
        },
        "body": body,
    }


class PortfolioApiTest(unittest.TestCase):
    def test_a_string_body_resets_a_breaker_whose_cause_has_cleared(self) -> None:
        records = MemoryRecords()
        records.put({"pk": "JOB#reconcile", "sk": "RUN#2026-12-04T00:00:00.000Z", "status": "succeeded"})
        breakers.trip("ledger_mismatch", "books differed", {}, records, "2026-12-04T00:00:00Z")
        breakers.trip("data_stale", "drill", {}, records, "2026-12-04T00:00:00Z")
        event = _event(
            "/v1/admin/breakers/ledger_mismatch/reset",
            json.dumps({"note": "the newest reconcile is clean"}),
        )
        with (
            patch("store.get", records.get),
            patch("store.put", records.put),
            patch("store.query_pk", records.query_pk),
        ):
            refused = portfolio_api.reset_breaker(
                _event("/v1/admin/breakers/data_stale/reset", json.dumps({"note": "ingest has not finished"}))
            )
            reset = portfolio_api.reset_breaker(event)
            listed = portfolio_api.list_breakers({})
        self.assertEqual(refused["statusCode"], 400)
        self.assertEqual(reset["statusCode"], 200)
        self.assertFalse(json.loads(reset["body"])["breaker"]["tripped"])
        rows = {item["name"]: item for item in json.loads(listed["body"])["breakers"]}
        self.assertTrue(rows["ledger_mismatch"]["canReset"] or not rows["ledger_mismatch"]["tripped"])
        self.assertFalse(rows["data_stale"]["canReset"])

    def test_positions_and_briefs_come_from_the_books(self) -> None:
        records = MemoryRecords()
        ledger.open_account({"equity": "1000"}, records, "2026-12-03T00:00:00Z")
        ledger.book_fills(
            [
                {
                    "id": "fill-1",
                    "activity_type": "FILL",
                    "side": "buy",
                    "qty": "2",
                    "price": "10",
                    "symbol": "AAA",
                    "transaction_time": "2026-12-04T15:00:00Z",
                }
            ],
            records,
        )
        brief.store_brief({"date": "2026-12-04", "kind": "daily", "headline": "No action today"}, records)

        def query_gsi1(pk: str, prefix: str = "") -> list:
            del prefix
            return [dict(item) for item in records.items.values() if item.get("gsi1pk") == pk]

        with patch("store.query_pk", records.query_pk), patch("store.query_gsi1", query_gsi1):
            held = json.loads(portfolio_api.positions({})["body"])["positions"]
            briefs = json.loads(portfolio_api.list_briefs({})["body"])["briefs"]
        self.assertEqual(held, [{"symbol": "AAA", "quantity": "2"}])
        self.assertEqual(briefs[0]["headline"], "No action today")

    def test_a_hold_shows_the_order_quantity(self) -> None:
        records = MemoryRecords()
        records.put(
            {
                "pk": "PORTFOLIO#paper",
                "sk": "ORDER#1",
                "orderId": "1",
                "symbol": "AAA",
                "quantity": 4,
            }
        )
        records.put(
            {
                "pk": "PORTFOLIO#paper",
                "sk": "HOLD#1",
                "holdId": "1",
                "orderId": "1",
                "symbol": "AAA",
                "executeAt": "2026-12-07T09:45:00-05:00",
            }
        )
        with patch("store.query_pk", records.query_pk):
            holds = json.loads(portfolio_api.list_holds({})["body"])["holds"]
        self.assertEqual(holds[0]["quantity"], 4)


if __name__ == "__main__":
    unittest.main()
