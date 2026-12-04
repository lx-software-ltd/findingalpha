"""Each gate criterion can pass, fail, or be not measurable yet."""

from __future__ import annotations

import unittest

import gate


def _rate(due: list[str], runs: dict[str, str]) -> float:
    """A missing run fails. A skipped stop and a partial chunk are left out."""
    considered = 0
    succeeded = 0
    for day in due:
        status = runs.get(day)
        if status in {"skipped_disabled", "partial"}:
            continue
        considered += 1
        if status == "succeeded":
            succeeded += 1
    return succeeded / considered if considered else 0.0


class GateTest(unittest.TestCase):
    def test_each_criterion_has_three_outcomes(self) -> None:
        passing = {
            "paperDays": 180,
            "leverageRulesActiveDays": 90,
            "jobSuccessRate": 0.95,
            "unexplainedReconcileDifferences": 0,
            "ordersWithThesisAndCitation": 1,
            "monthlyCostWithinBudget": 45,
            "drillPassed": 60,
            "provisionalRegisterEntries": 0,
            "kbEvaluationPassed": True,
            "ownerTasksDone": "O17",
            "backtestHash": "abc",
            "registerHash": "abc",
            "backtestBeatsNetBenchmark": True,
        }
        failing = {
            "paperDays": 1,
            "leverageRulesActiveDays": 1,
            "jobSuccessRate": 0.5,
            "unexplainedReconcileDifferences": 2,
            "ordersWithThesisAndCitation": 0.5,
            "monthlyCostWithinBudget": 90,
            "drillPassed": 61,
            "provisionalRegisterEntries": 4,
            "kbEvaluationPassed": False,
            "ownerTasksDone": "O15",
            "backtestHash": "abc",
            "registerHash": "abc",
            "backtestBeatsNetBenchmark": False,
        }
        cases: list[tuple[dict[str, object], str]] = [(passing, "pass"), (failing, "fail"), ({}, "not_measurable")]
        for evidence, expected in cases:
            rows = {item["id"]: item["status"] for item in gate.evaluate("2026-12-04", evidence)}
            self.assertTrue(all(status == expected for status in rows.values()), rows)

    def test_a_register_change_makes_the_backtest_not_measurable(self) -> None:
        rows = gate.evaluate(
            "2026-12-04",
            {"backtestHash": "old", "registerHash": "new", "backtestBeatsNetBenchmark": True},
        )
        found = next(item for item in rows if item["id"] == "backtestBeatsNetBenchmark")
        self.assertEqual(found["status"], "not_measurable")

    def test_a_missing_job_run_counts_as_a_failure(self) -> None:
        self.assertEqual(_rate(["2026-12-04"], {}), 0.0)
        self.assertEqual(_rate(["2026-12-04", "2026-12-05"], {"2026-12-04": "succeeded", "2026-12-05": "partial"}), 1.0)

    def test_a_non_numeric_value_is_not_measurable(self) -> None:
        rows = gate.evaluate("2026-12-04", {"paperDays": "nope"})
        found = next(item for item in rows if item["id"] == "paperDays")
        self.assertEqual(found["status"], "not_measurable")

    def test_the_phase_is_never_live(self) -> None:
        results = gate.evaluate("2026-12-04", {})
        self.assertEqual(gate.phase(results, paper_started=False), "build")
        self.assertEqual(gate.phase(results, paper_started=True), "paper")
        passed = [{"id": "paperDays", "status": "pass"}]
        self.assertEqual(gate.phase(passed, paper_started=True), "gate_ready")
        text = gate.report("2026-12-04", results, "the book is flat")
        self.assertTrue(text.endswith("This report does not start real-money trading."))
        self.assertNotIn("live", text)


if __name__ == "__main__":
    unittest.main()
