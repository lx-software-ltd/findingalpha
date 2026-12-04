"""Thesis versions: the effect M09 should apply, and a crash cannot erase the active row."""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

import store
import thesis_store


class _Memory:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}
        self.order: list[str] = []

    def put(self, item: dict[str, Any]) -> None:
        self.order.append(f"put:{item['sk']}")
        self.items[(str(item["pk"]), str(item["sk"]))] = dict(item)

    def query_pk(self, pk: str, prefix: str = "") -> list[dict[str, Any]]:
        return [dict(item) for (key, sk), item in self.items.items() if key == pk and sk.startswith(prefix)]

    def query_gsi1(self, gsi1pk: str, prefix: str = "") -> list[dict[str, Any]]:
        return [
            dict(item)
            for item in self.items.values()
            if item.get("gsi1pk") == gsi1pk and str(item.get("gsi1sk") or "").startswith(prefix)
        ]

    def update(
        self, pk: str, sk: str, expression: str, values: dict[str, Any], names: dict[str, str] | None = None
    ) -> None:
        del expression, names
        self.order.append(f"update:{sk}")
        row = self.items[(pk, sk)]
        row["status"] = values[":superseded"]
        row.pop("gsi1pk", None)
        row.pop("gsi1sk", None)


class ThesisStoreTests(unittest.TestCase):
    def _apply(self, memory: _Memory, **case: Any) -> dict[str, Any] | None:
        with (
            patch.object(store, "put", memory.put),
            patch.object(store, "query_pk", memory.query_pk),
            patch.object(store, "update", memory.update),
        ):
            return thesis_store.apply(case, now="2026-11-02T00:00:00.000Z")

    def test_an_uncited_avoid_on_a_name_we_do_not_hold_writes_nothing(self) -> None:
        memory = _Memory()
        written = self._apply(memory, symbol="AAA", held=False, chair={"decision": "avoid"})
        self.assertIsNone(written)
        self.assertEqual(memory.items, {})

    def test_a_cited_avoid_on_a_name_we_do_not_hold_is_stored(self) -> None:
        memory = _Memory()
        written = self._apply(
            memory, symbol="AAA", held=False, chair={"decision": "avoid", "thesis": "Leave.", "citations": ["F1"]}
        )
        assert written is not None
        self.assertEqual(written["status"], "exit")
        self.assertEqual(written["decision"], "avoid")
        self.assertEqual(written["citations"], ["F1"])

    def test_a_refused_buy_on_a_name_we_do_not_hold_writes_nothing(self) -> None:
        memory = _Memory()
        written = self._apply(
            memory,
            symbol="AAA",
            held=False,
            chair={"decision": "avoid", "buyRefused": True, "citations": ["F1"]},
        )
        self.assertIsNone(written)
        self.assertEqual(memory.items, {})

    def test_an_exit_keeps_the_reason_and_the_invalid_flag(self) -> None:
        memory = _Memory()
        written = self._apply(
            memory,
            symbol="AAA",
            held=True,
            runId="run-1",
            chair={
                "decision": "avoid",
                "thesis": "Leave.",
                "rationale": "Debt rose.",
                "invalid": True,
                "citations": ["F1"],
            },
        )
        assert written is not None
        self.assertEqual(written["status"], "exit")
        self.assertEqual(written["positionEffect"], "exit")
        self.assertEqual(written["reason"], "Debt rose.")
        self.assertTrue(written["invalid"])
        self.assertEqual(written["gsi1pk"], "THESIS_EXIT")

    def test_an_avoid_without_a_citation_does_not_exit(self) -> None:
        memory = _Memory()
        written = self._apply(
            memory, symbol="AAA", held=True, chair={"decision": "avoid", "thesis": "Leave.", "citations": []}
        )
        self.assertIsNone(written)
        self.assertEqual(memory.items, {})

    def test_hold_on_a_name_we_do_not_own_is_a_pass(self) -> None:
        memory = _Memory()
        written = self._apply(memory, symbol="AAA", held=False, chair={"decision": "hold", "thesis": "Wait."})
        assert written is not None
        self.assertEqual(written["status"], "active")
        self.assertEqual(written["positionEffect"], "pass")

    def test_buy_sets_open_or_keep(self) -> None:
        fresh = self._apply(_Memory(), symbol="AAA", held=False, chair={"decision": "buy", "thesis": "Own it."})
        held = self._apply(_Memory(), symbol="BBB", held=True, chair={"decision": "buy", "thesis": "Keep it."})
        assert fresh is not None and held is not None
        self.assertEqual(fresh["positionEffect"], "open")
        self.assertEqual(held["positionEffect"], "keep")

    def test_the_new_version_is_written_before_the_old_one_is_cleared(self) -> None:
        memory = _Memory()
        memory.put(
            {
                "pk": "THESIS#AAA",
                "sk": "V#old",
                "status": "active",
                "gsi1pk": "THESIS_ACTIVE",
                "gsi1sk": "2026-10-01T00:00:00.000Z#AAA",
            }
        )
        memory.order.clear()
        written = self._apply(memory, symbol="AAA", held=True, chair={"decision": "hold", "thesis": "Still."})
        assert written is not None
        self.assertLess(memory.order.index(f"put:{written['sk']}"), memory.order.index("update:V#old"))
        self.assertEqual(memory.items[("THESIS#AAA", "V#old")]["status"], "superseded")
        self.assertEqual(memory.items[("THESIS#AAA", written["sk"])]["gsi1pk"], "THESIS_ACTIVE")

    def test_a_crash_while_clearing_still_leaves_the_new_thesis(self) -> None:
        memory = _Memory()
        memory.put(
            {
                "pk": "THESIS#AAA",
                "sk": "V#old",
                "status": "active",
                "gsi1pk": "THESIS_ACTIVE",
                "gsi1sk": "2026-10-01T00:00:00.000Z#AAA",
            }
        )

        def crash(*_args, **_kwargs):
            raise RuntimeError("between the writes")

        with (
            patch.object(store, "put", memory.put),
            patch.object(store, "query_pk", memory.query_pk),
            patch.object(store, "update", crash),
        ):
            with self.assertRaises(RuntimeError):
                thesis_store.apply(
                    {"symbol": "AAA", "held": False, "chair": {"decision": "buy", "thesis": "Own it."}},
                    now="2026-11-02T00:00:00.000Z",
                )
        fresh = memory.items[("THESIS#AAA", "V#2026-11-02T00:00:00.000Z")]
        self.assertEqual(fresh["status"], "active")
        self.assertEqual(memory.items[("THESIS#AAA", "V#old")]["status"], "active")

    def test_retire_drops_an_unheld_name_and_keeps_a_holding(self) -> None:
        memory = _Memory()
        for symbol in ("AAA", "BBB", "CCC"):
            memory.put(
                {
                    "pk": f"THESIS#{symbol}",
                    "sk": "V#old",
                    "symbol": symbol,
                    "status": "active",
                    "gsi1pk": "THESIS_ACTIVE",
                    "gsi1sk": f"2026-10-01T00:00:00.000Z#{symbol}",
                }
            )
        with (
            patch.object(store, "query_gsi1", memory.query_gsi1),
            patch.object(store, "query_pk", memory.query_pk),
            patch.object(store, "update", memory.update),
        ):
            retired = thesis_store.retire_unconfirmed({"AAA"}, {"CCC"})
        self.assertEqual(retired, ["BBB"])
        self.assertEqual(memory.items[("THESIS#BBB", "V#old")]["status"], "superseded")
        self.assertNotIn("gsi1pk", memory.items[("THESIS#BBB", "V#old")])
        self.assertEqual(memory.items[("THESIS#AAA", "V#old")]["gsi1pk"], "THESIS_ACTIVE")
        self.assertEqual(memory.items[("THESIS#CCC", "V#old")]["gsi1pk"], "THESIS_ACTIVE")
