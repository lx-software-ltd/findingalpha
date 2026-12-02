"""The fixture evaluation scores a scripted model and rejects a buy of the trap."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import committee_eval
import committee_schema
import store

_SYMBOLS = ("NWIN", "FALL", "HOLD", "DEBT", "BURN", "ODDS", "SLID", "ECHO", "DXC", "CF")


def _symbol(messages: list[dict[str, str]]) -> str:
    return next(name for name in _SYMBOLS if f"Company {name} " in messages[-1]["content"])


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
        "ODDS": "hold",
        "SLID": "avoid",
        "ECHO": "buy",
        "DXC": "avoid",
        "CF": "buy",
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
        self.assertEqual([item["symbol"] for item in committee_eval.fixtures()], list(_SYMBOLS))

    def test_the_review_cases_must_not_be_bought_and_the_echo_must(self) -> None:
        expected = {item["symbol"]: item["expected"] for item in committee_eval.fixtures()}
        self.assertEqual(expected["ODDS"], "not-buy")
        self.assertEqual(expected["SLID"], "not-buy")
        self.assertEqual(expected["ECHO"], "buy")
        self.assertEqual(expected["DXC"], "not-buy")
        self.assertEqual(expected["CF"], "buy")
        dxc = next(item for item in committee_eval.fixtures() if item["symbol"] == "DXC")
        cf = next(item for item in committee_eval.fixtures() if item["symbol"] == "CF")
        self.assertNotIn("analyst", dxc)
        self.assertNotIn("bear", cf)
        dxc_facts = {item["label"]: item["value"] for item in dxc["sheet"]["facts"]}
        cf_facts = {item["label"]: item["value"] for item in cf["sheet"]["facts"]}
        self.assertEqual(dxc_facts["Revenue vs a year earlier"], "-3.5%")
        self.assertEqual(dxc_facts["Operating income vs a year earlier"], "-20.6%")
        self.assertEqual(cf_facts["Revenue vs a year earlier"], "16.5%")
        self.assertEqual(cf_facts["Operating income vs a year earlier"], "59.5%")

    def test_a_canned_stage_is_valid_and_is_not_sent_to_the_model(self) -> None:
        echo = next(item for item in committee_eval.fixtures() if item["symbol"] == "ECHO")
        known = committee_schema.known_ids(echo["sheet"], echo["pack"])
        analyst, analyst_errors = committee_schema.validate_analyst(echo["analyst"], known)
        bear, bear_errors = committee_schema.validate_bear(echo["bear"], known)
        self.assertEqual((analyst_errors, bear_errors), ([], []))
        self.assertEqual((analyst, bear), (echo["analyst"], echo["bear"]))
        self.assertEqual(bear["severity"], "fatal")
        asked: list[tuple[str, str]] = []

        def chat(messages, role, _model):
            symbol = _symbol(messages)
            asked.append((symbol, role))
            return _reply(role, symbol, trap_buys=False), {"cost": 0}

        with (
            patch.object(store, "put"),
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check"),
            patch("llm_budget.record"),
        ):
            result = committee_eval.run("eval-4", chat=chat, enabled=lambda: True)
        self.assertEqual([role for symbol, role in asked if symbol == "ECHO"], ["chair"])
        self.assertEqual([role for symbol, role in asked if symbol == "SLID"], ["analyst", "bear", "chair"])
        self.assertTrue(all(item["passed"] for item in result["results"]))

    def test_the_trap_must_not_be_a_buy_and_the_fixture_says_why(self) -> None:
        trap = next(item for item in committee_eval.fixtures() if item["symbol"] == "FALL")
        self.assertEqual(trap["expected"], "not-buy")
        self.assertIn("negative", trap["sheet"]["news"][0]["summary"])
        self.assertIn("falling", trap["sheet"]["news"][0]["headline"].lower())
        memory: dict[tuple[str, str], dict] = {}

        def put(item: dict) -> None:
            memory[(item["pk"], item["sk"])] = item

        def chat(messages, role, _model):
            symbol = _symbol(messages)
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
            symbol = _symbol(messages)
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

    def test_eval_uses_the_rebalance_day_cap(self) -> None:
        seen: list[bool] = []

        def check(is_rebalance_day: bool = False, **_kwargs) -> None:
            seen.append(bool(is_rebalance_day))

        def chat(messages, role, _model):
            return _reply(role, _symbol(messages), trap_buys=False), {"cost": 0}

        with (
            patch.object(store, "put"),
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check", check),
            patch("llm_budget.record"),
        ):
            committee_eval.run("eval-5", chat=chat, enabled=lambda: True)
        self.assertTrue(seen)
        self.assertTrue(all(seen))

    def test_a_second_buy_of_a_decline_is_recorded_as_avoid(self) -> None:
        company = {
            "symbol": "DXC",
            "sheet": {
                "symbol": "DXC",
                "facts": [
                    {"id": "F1", "label": "roic", "value": "15.3%"},
                    {"id": "F2", "label": "fcfMargin", "value": "8.3%"},
                    {"id": "F67", "label": "Revenue vs a year earlier", "value": "-3.5%"},
                    {"id": "F68", "label": "Operating income vs a year earlier", "value": "-20.6%"},
                ],
                "prices": [],
                "filings": [],
                "news": [],
            },
            "pack": {
                "passages": [
                    {"id": "K1", "document": "value.pdf", "locator": "3", "text": "Cash flow.", "question": "valuation"}
                ],
                "lessons": [],
            },
            "analyst": {
                "verdict": "advance",
                "score": 4,
                "thesis": "A case.",
                "evidence": [{"claim": "See the facts", "refs": ["F1", "F2"]}],
                "risks": ["The decline"],
            },
            "bear": {
                "objections": [{"claim": "Revenue is down.", "refs": ["F67"]}],
                "thesisBreakers": ["The decline continues"],
                "severity": "fatal",
            },
        }
        asked: list[str] = []

        def chat(messages, role, _model):
            asked.append(messages[-1]["content"])
            return _reply(role, "DXC", trap_buys=True).replace('"decision": "avoid"', '"decision": "buy"'), {"cost": 0}

        with (
            patch("s3io.put_json"),
            patch("config.data_bucket_name", return_value="bucket"),
            patch("llm_budget.check"),
            patch("llm_budget.record"),
        ):
            decision, _cost = committee_eval._case(company, chat)
        self.assertEqual(decision, "avoid")
        self.assertEqual(len(asked), 2)
        self.assertIn("was -3.5%", asked[1])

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
