"""Committee reads and the dry-run body."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import api_handler
import committee_api
import store


class _Memory:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def put(self, item: dict) -> None:
        self.items.append(item)

    def get(self, pk: str, sk: str) -> dict | None:
        return next((item for item in self.items if item.get("pk") == pk and item.get("sk") == sk), None)

    def query_pk(self, pk: str, prefix: str = "") -> list[dict]:
        return [item for item in self.items if item.get("pk") == pk and str(item.get("sk") or "").startswith(prefix)]

    def query_gsi1(self, gsi: str, prefix: str = "") -> list[dict]:
        del prefix
        return [item for item in self.items if item.get("gsi1pk") == gsi]


def _event(path: str) -> dict:
    return {"requestContext": {"http": {"method": "GET", "path": path}}}


class ApiTests(unittest.TestCase):
    def test_routes_and_a_thesis_read(self) -> None:
        routes = {(route.method, route.pattern, route.key_scope) for route in api_handler.ROUTES}
        self.assertIn(("GET", "/committee/runs", "research"), routes)
        self.assertIn(("GET", "/costs", "system"), routes)
        self.assertIn(("GET", "/proposals", "research"), routes)
        memory = _Memory()
        memory.put(
            {
                "pk": "THESIS#AAA",
                "sk": "V#1",
                "gsi1pk": "THESIS_ACTIVE",
                "gsi1sk": "1#AAA",
                "symbol": "AAA",
                "decision": "buy",
                "thesis": "Own it.",
                "createdAt": "2026-11-01T00:00:00.000Z",
            }
        )
        with (
            patch.object(store, "query_gsi1", memory.query_gsi1),
            patch.object(store, "get", memory.get),
            patch.object(store, "query_pk", memory.query_pk),
        ):
            listed = json.loads(committee_api.list_theses(_event("/theses"))["body"])
            one = json.loads(committee_api.get_thesis(_event("/theses/AAA"))["body"])
            missing = committee_api.get_thesis(_event("/theses/ZZZ"))
        self.assertEqual(listed["theses"][0]["symbol"], "AAA")
        self.assertNotIn("pk", listed["theses"][0])
        self.assertEqual(one["versions"][0]["thesis"], "Own it.")
        self.assertEqual(missing["statusCode"], 404)

    def test_a_dry_run_takes_three_symbols(self) -> None:
        event = {"body": json.dumps({"symbols": ["AAA", "BBB", "CCC"]})}
        parsed = api_handler._run_params("committee_dry_run", event)
        assert isinstance(parsed, tuple)
        params, _size = parsed
        self.assertEqual(params["symbols"], ["AAA", "BBB", "CCC"])
        self.assertEqual(api_handler._run_params("committee_dry_run", {"body": "{}"}), "symbols must be three tickers")
