"""Breakers fail closed, and a buy-only breaker still allows a sale."""

from __future__ import annotations

import unittest

import breakers
from memory_records import MemoryRecords


class _Broken:
    def get(self, pk: str, sk: str) -> dict[str, str]:
        raise RuntimeError(pk)


class BreakersTest(unittest.TestCase):
    def test_a_read_error_blocks(self) -> None:
        self.assertEqual(breakers.blocking("sell", _Broken()), ["unreadable"])

    def test_a_second_trip_does_not_alert_again(self) -> None:
        records = MemoryRecords()
        sent: list[str] = []

        def _alert(_subject: str, lines: list[str]) -> None:
            sent.append(lines[0])

        breakers.trip("drawdown_halt", "drawdown", {}, records, "2026-12-04", alert=_alert)
        breakers.trip("drawdown_halt", "still down", {}, records, "2026-12-05", alert=_alert)
        self.assertEqual(sent, ["drawdown"])

    def test_tripping_twice_keeps_the_first_reason(self) -> None:
        records = MemoryRecords()
        breakers.trip("data_stale", "first", {}, records, "2026-12-04")
        again = breakers.trip("data_stale", "second", {}, records, "2026-12-05")
        self.assertEqual(again["reason"], "first")
        self.assertEqual(again["trippedAt"], "2026-12-04")

    def test_reset_is_refused_while_the_cause_remains(self) -> None:
        records = MemoryRecords()
        breakers.trip("ledger_mismatch", "books differ", {}, records, "2026-12-04")
        with self.assertRaises(breakers.BreakerError):
            breakers.reset(
                "ledger_mismatch", "owner", "checked the books", records, {"reconcile_clean": False}, "2026-12-05"
            )

    def test_reset_needs_a_note(self) -> None:
        records = MemoryRecords()
        breakers.trip("drawdown_halt", "drawdown", {}, records, "2026-12-04")
        with self.assertRaises(breakers.BreakerError):
            breakers.reset("drawdown_halt", "owner", "short", records, {}, "2026-12-05")

    def test_a_buy_breaker_does_not_block_a_sell(self) -> None:
        records = MemoryRecords()
        breakers.trip("drawdown_halt", "drawdown", {}, records, "2026-12-04")
        self.assertEqual(breakers.blocking("sell", records), [])
        self.assertEqual(breakers.blocking("buy", records), ["drawdown_halt"])

    def test_an_unknown_name_is_rejected(self) -> None:
        with self.assertRaises(breakers.BreakerError):
            breakers.trip("made_up", "no", {}, MemoryRecords(), "2026-12-04")

    def test_three_failed_runs_trip_the_job_breaker(self) -> None:
        records = MemoryRecords()
        for index in range(3):
            records.put({"pk": "JOB#reconcile", "sk": f"RUN#{index}", "status": "failed"})
        breakers.note_job_result("reconcile", records, "2026-12-04")
        row = records.get("BREAKER#job_failures", "STATE")
        assert row is not None
        self.assertTrue(row["tripped"])


if __name__ == "__main__":
    unittest.main()
