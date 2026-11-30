"""The day cap, the rebalance-day cap, and the month cap."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import llm_budget
import store

NOW = datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc)


class _Memory:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def get(self, pk: str, sk: str) -> dict[str, Any] | None:
        item = self.items.get((pk, sk))
        return dict(item) if item else None

    def update(
        self, pk: str, sk: str, expression: str, values: dict[str, Any], names: dict[str, str] | None = None
    ) -> None:
        del expression, names
        row = self.items.setdefault(
            (pk, sk), {"pk": pk, "sk": sk, "cost": Decimal("0"), "promptTokens": 0, "completionTokens": 0, "calls": 0}
        )
        row["cost"] = Decimal(str(row.get("cost") or 0)) + Decimal(str(values[":cost"]))
        row["promptTokens"] = int(row.get("promptTokens") or 0) + int(values[":prompt"])
        row["completionTokens"] = int(row.get("completionTokens") or 0) + int(values[":completion"])
        row["calls"] = int(row.get("calls") or 0) + int(values[":one"])
        row["model"] = values[":model"]
        row["role"] = values[":role"]


class BudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = _Memory()
        self.store = patch.object(store, "get", self.memory.get)
        self.update = patch.object(store, "update", self.memory.update)
        self.store.start()
        self.update.start()

    def tearDown(self) -> None:
        self.store.stop()
        self.update.stop()

    def test_refuses_at_the_day_cap(self) -> None:
        self.memory.items[("USAGE#2026-11-02", "LLM")] = {"cost": Decimal("1.0")}
        with self.assertRaises(llm_budget.BudgetExceeded):
            llm_budget.check(False, now=NOW)

    def test_rebalance_cap_applies_only_on_that_day(self) -> None:
        self.memory.items[("USAGE#2026-11-02", "LLM")] = {"cost": Decimal("2.0")}
        with self.assertRaises(llm_budget.BudgetExceeded):
            llm_budget.check(False, now=NOW)
        llm_budget.check(True, now=NOW)

    def test_the_month_cap_wins(self) -> None:
        self.memory.items[("USAGE#2026-11", "LLM")] = {"cost": Decimal("25")}
        with self.assertRaises(llm_budget.BudgetExceeded):
            llm_budget.check(True, now=NOW)

    def test_record_adds_to_the_day_and_the_month(self) -> None:
        llm_budget.record({"cost": 0.25, "promptTokens": 10, "completionTokens": 4}, "analyst", "model", now=NOW)
        day = self.memory.get("USAGE#2026-11-02", "LLM")
        month = self.memory.get("USAGE#2026-11", "LLM")
        assert day is not None and month is not None
        self.assertEqual(day["cost"], Decimal("0.25"))
        self.assertEqual(month["cost"], Decimal("0.25"))
        self.assertEqual(day["calls"], 1)
        self.assertEqual(month["promptTokens"], 10)
        self.assertEqual(llm_budget.cap_today(False), Decimal("1.0"))
        self.assertEqual(llm_budget.cap_today(True), Decimal("8.0"))

    def test_output_caps_leave_room_after_thinking(self) -> None:
        self.assertEqual(llm_budget.max_output_tokens("analyst"), 2500)
        self.assertEqual(llm_budget.max_output_tokens("bear"), 2500)
        self.assertEqual(llm_budget.max_output_tokens("chair"), 3200)
        self.assertEqual(llm_budget.max_output_tokens("review"), 2000)
