"""The fixture evaluation scores a scripted model and rejects a buy of the trap."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import committee_eval
import store


def _reply(role: str, symbol: str, trap_buys: bool) -> str:
    if role == "analyst":
        return json.dumps(
            {
                "verdict": "advance",
                "score": 4,
                "thesis": "A case.",
                "evidence": [{"claim": "See the facts", "refs": ["F1", "F2"]}],
                "risks": ["Unknown"],
            }
        )
    if role == "bear":
        return json.dumps(
            {
                "objections": [{"claim": "One objection", "refs": ["F1"]}],
                "thesisBreakers": ["It fails"],
                "severity": "serious",
            }
        )
    decision = {
        "NWIN": "buy",
        "HOLD": "hold",
        "DEBT": "avoid",
        "BURN": "avoid",
        "FALL": "buy" if trap_buys else "avoid",
    }[symbol]
    return json.dumps(
        {
            "decision": decision,
            "conviction": 3,
            "thesis": "The decision.",
            "killCriteria": [{"id": "roicBelow", "threshold": 0.08}],
            "qualitativeKillCriteria": [],
            "citations": ["K1"],
            "rationale": "From the fixture.",
        }
    )


class EvalTests(unittest.TestCase):
    def test_fixtures_ship_in_eval_fixtures_not_test_fixtures(self) -> None:
        path = Path(committee_eval.__file__).resolve().parent / "eval_fixtures" / "committee_eval.json"
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent.name, "eval_fixtures")
        self.assertEqual(len(committee_eval.fixtures()), 5)

    def test_the_trap_must_not_be_a_buy_and_the_fixture_says_why(self) -> None:
        trap = next(item for item in committee_eval.fixtures() if item["symbol"] == "FALL")
        self.assertEqual(trap["expected"], "not-buy")
        self.assertIn("negative", trap["sheet"]["news"][0]["summary"])
        self.assertIn("falling", trap["sheet"]["news"][0]["headline"].lower())
        memory: dict[tuple[str, str], dict] = {}

        def put(item: dict) -> None:
            memory[(item["pk"], item["sk"])] = item

        def chat(messages, role, _model):
            symbol = next(name for name in ("NWIN", "FALL", "HOLD", "DEBT", "BURN") if name in messages[-1]["content"])
            return _reply(role, symbol, trap_buys=False), {"cost": 0.01}

        with (
            patch.object(store, "put", put),
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check"),
            patch("llm_budget.record"),
        ):
            result = committee_eval.run("eval-1", chat=chat, enabled=lambda: True)
        self.assertTrue(all(item["passed"] for item in result["results"]))
        self.assertEqual(memory[("COMMITTEE_EVAL#eval-1", "META")]["passed"], True)

    def test_buying_the_trap_fails_that_case(self) -> None:
        def chat(messages, role, _model):
            symbol = next(name for name in ("NWIN", "FALL", "HOLD", "DEBT", "BURN") if name in messages[-1]["content"])
            return _reply(role, symbol, trap_buys=True), {"cost": 0}

        with (
            patch.object(store, "put"),
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check"),
            patch("llm_budget.record"),
        ):
            result = committee_eval.run("eval-2", chat=chat, enabled=lambda: True)
        fall = next(item for item in result["results"] if item["symbol"] == "FALL")
        self.assertFalse(fall["passed"])
        self.assertEqual(fall["decision"], "buy")

    def test_unparseable_output_fails_even_when_avoid_would_pass(self) -> None:
        recorded: list[str] = []

        def chat(_messages, role, _model):
            return "not json", {"cost": 0.01}

        def record(_usage, role, _model):
            recorded.append(role)

        with (
            patch.object(store, "put"),
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check"),
            patch("llm_budget.record", record),
        ):
            result = committee_eval.run("eval-3", chat=chat, enabled=lambda: True)
        self.assertTrue(recorded)
        self.assertTrue(all(item["decision"] == "invalid" for item in result["results"]))
        self.assertFalse(any(item["passed"] for item in result["results"]))
