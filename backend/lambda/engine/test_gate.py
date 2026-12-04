"""Each gate criterion can pass, fail, or be not measurable yet."""

from __future__ import annotations

import unittest
from datetime import date

import gate
import methodology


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
            "screenShadowRecorded": True,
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
            "screenShadowRecorded": False,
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

    def test_observed_uses_the_scoring_hash_and_the_saved_run(self) -> None:
        register = {
            "backtest": {"portfolioSize": 20},
            "composite": {"groupWeights": {"quality": 1}},
            "factors": [
                {
                    "id": "roic",
                    "group": "quality",
                    "direction": "higher",
                    "formula": "a / b",
                    "implementation": "factors_quality.roic",
                }
            ],
        }

        class Books:
            def query_pk(self, pk: str, prefix: str = "") -> list:
                del pk, prefix
                return []

            def query_gsi1(self, pk: str, prefix: str = "") -> list:
                del prefix
                self.seen = pk
                return [
                    {
                        "status": "done",
                        "portfolioSize": 20,
                        "registerHash": "old",
                        "createdAt": "2026-11-30T00:00:00Z",
                        "beatsNetBenchmark": True,
                    }
                ]

        books = Books()
        evidence, started = gate.observed(books, register, date(2026, 12, 4))
        self.assertFalse(started)
        self.assertEqual(books.seen, "BACKTESTS")
        self.assertEqual(evidence["registerHash"], methodology.scoring_hash(register))
        self.assertEqual(evidence["backtestHash"], "old")
        self.assertIs(evidence["backtestBeatsNetBenchmark"], True)
        rows = gate.evaluate("2026-12-04", evidence)
        found = next(item for item in rows if item["id"] == "backtestBeatsNetBenchmark")
        self.assertEqual(found["status"], "not_measurable")

    def test_only_an_invested_day_and_an_applied_rule_count(self) -> None:
        class Store:
            def query_pk(self, pk: str, prefix: str = "") -> list:
                del pk
                if prefix == "SNAP#":
                    return [
                        {"date": "2026-12-01", "gross": 0, "level": 1},
                        {"date": "2026-12-02", "gross": 1, "rulesApplied": True},
                        {"date": "2026-12-03", "gross": 1, "rulesApplied": False, "level": 1},
                    ]
                if prefix == "BOOK#":
                    return [{"sk": "BOOK#2026-12-02"}]
                return []

            def query_gsi1(self, pk: str, prefix: str = "") -> list:
                del pk, prefix
                return []

            def get(self, pk: str, sk: str) -> None:
                del pk, sk
                return None

        evidence, started = gate.observed(Store(), {"factors": []}, date(2026, 12, 4))
        self.assertFalse(started)
        self.assertEqual(evidence["paperDays"], 2)
        self.assertEqual(evidence["leverageRulesActiveDays"], 1)
        self.assertIs(evidence["screenShadowRecorded"], True)


if __name__ == "__main__":
    unittest.main()
