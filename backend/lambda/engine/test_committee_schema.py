"""Every validation rule, including fences, prose, and unknown refs."""

from __future__ import annotations

import unittest

import committee_schema

KNOWN = {"F1", "F2", "K1", "N1"}


def _analyst(**overrides):
    body = {
        "verdict": "advance",
        "score": 4,
        "thesis": "A case.",
        "evidence": [{"claim": "Returns", "refs": ["F1", "F2"]}],
        "risks": ["Slowdown"],
        "extra": "drop me",
    }
    body.update(overrides)
    return body


def _chair(**overrides):
    body = {
        "decision": "hold",
        "conviction": 3,
        "thesis": "Wait.",
        "killCriteria": [{"id": "roicBelow", "threshold": 0.08}],
        "qualitativeKillCriteria": ["Debt"],
        "citations": ["K1"],
        "rationale": "Not enough.",
        "extra": "drop me",
    }
    body.update(overrides)
    return body


def _trend(revenue: str, income: str) -> dict:
    return {
        "facts": [
            {"id": "F67", "label": "Revenue vs a year earlier", "value": revenue},
            {"id": "F68", "label": "Operating income vs a year earlier", "value": income},
        ]
    }


class SchemaTests(unittest.TestCase):
    def test_a_code_fence_parses_and_extra_prose_fails(self) -> None:
        fenced, errors = committee_schema.parse_reply('```json\n{"verdict": "advance"}\n```')
        self.assertEqual(errors, [])
        assert fenced is not None
        self.assertEqual(fenced["verdict"], "advance")
        _value, prose = committee_schema.parse_reply('{"verdict": "advance"} thanks')
        self.assertEqual(prose, ["extra prose"])

    def test_unknown_keys_are_dropped_and_enums_are_checked(self) -> None:
        clean, errors = committee_schema.validate_analyst(_analyst(), KNOWN)
        self.assertEqual(errors, [])
        self.assertNotIn("extra", clean)
        _clean, bad = committee_schema.validate_analyst(_analyst(verdict="maybe", score=9), KNOWN)
        self.assertIn("verdict", bad)
        self.assertIn("score", bad)

    def test_empty_refs_are_dropped_and_an_unknown_ref_still_fails(self) -> None:
        bear = {
            "objections": [
                {"claim": "Returns may be an artefact.", "refs": ["F1", "F2"]},
                {"claim": "Revenue is not in the sheet.", "refs": []},
                {"claim": "Debt is not in the sheet."},
            ],
            "thesisBreakers": ["It fades"],
            "severity": "serious",
        }
        clean, errors = committee_schema.validate_bear(bear, KNOWN)
        self.assertEqual(errors, [])
        self.assertEqual([item["claim"] for item in clean["objections"]], ["Returns may be an artefact."])
        _clean, empty = committee_schema.validate_bear(
            {"objections": [{"claim": "Nothing to cite.", "refs": []}], "thesisBreakers": ["x"], "severity": "minor"},
            KNOWN,
        )
        self.assertIn("refs", empty)

    def test_an_unknown_ref_fails(self) -> None:
        _clean, errors = committee_schema.validate_analyst(
            _analyst(evidence=[{"claim": "Nope", "refs": ["F9"]}]),
            KNOWN,
        )
        self.assertIn("refs", errors)

    def test_a_buy_needs_a_citation_two_facts_and_a_kill_criterion(self) -> None:
        analyst = {"evidence": [{"claim": "Returns", "refs": ["F1", "F2"]}]}
        clean, errors = committee_schema.validate_chair(_chair(decision="buy"), KNOWN, analyst)
        self.assertEqual(errors, [])
        self.assertEqual(clean["decision"], "buy")
        _clean, thin = committee_schema.validate_chair(
            _chair(decision="buy", citations=[], killCriteria=[]),
            KNOWN,
            {"evidence": [{"refs": ["F1"]}]},
        )
        self.assertIn("buy citations", thin)
        self.assertIn("buy facts", thin)
        self.assertIn("buy kill criteria", thin)
        _clean, repeated = committee_schema.validate_chair(
            _chair(decision="buy"),
            KNOWN,
            {"evidence": [{"refs": ["F1", "F1"]}]},
        )
        self.assertIn("buy facts", repeated)

    def test_a_threshold_outside_the_contract_fails(self) -> None:
        _clean, errors = committee_schema.validate_chair(
            _chair(killCriteria=[{"id": "roicBelow", "threshold": 0.9}, {"id": "madeUp", "threshold": 1}]),
            KNOWN,
        )
        self.assertIn("threshold", errors)
        self.assertIn("threshold roicBelow was 0.9, outside 0.0 to 0.2", errors)
        self.assertIn("killCriteria", errors)
        self.assertIn("killCriteria madeUp is not a listed id", errors)

    def test_a_buy_is_refused_only_when_both_year_changes_are_negative(self) -> None:
        both, errors = committee_schema.validate_chair(
            _chair(decision="buy"), KNOWN, _analyst(), _trend("-3.5%", "-20.6%")
        )
        self.assertIn(
            "buyRefusal Revenue vs a year earlier was -3.5%. Operating income vs a year earlier was -20.6%", errors
        )
        self.assertEqual(both["decision"], "buy")
        _clean, one = committee_schema.validate_chair(
            _chair(decision="buy"), KNOWN, _analyst(), _trend("-3.5%", "16.5%")
        )
        self.assertFalse(any(item.startswith("buyRefusal") for item in one))
        _clean, unknown = committee_schema.validate_chair(
            _chair(decision="buy"), KNOWN, _analyst(), _trend("-3.5%", "unknown")
        )
        self.assertFalse(any(item.startswith("buyRefusal") for item in unknown))
        _clean, flat = committee_schema.validate_chair(
            _chair(decision="buy"), KNOWN, _analyst(), _trend("-3.5%", "0.0%")
        )
        self.assertFalse(any(item.startswith("buyRefusal") for item in flat))
        _clean, held = committee_schema.validate_chair(_chair(decision="hold"), KNOWN, None, _trend("-3.5%", "-20.6%"))
        self.assertEqual(held, [])
        avoided = committee_schema.settle_chair(both, errors, held=False)
        kept = committee_schema.settle_chair(both, errors, held=True)
        self.assertEqual((avoided["decision"], avoided["buyRefused"]), ("avoid", True))
        self.assertNotIn("invalid", avoided)
        self.assertEqual((kept["decision"], kept["buyRefused"]), ("hold", True))

    def test_the_length_limits_apply(self) -> None:
        _clean, errors = committee_schema.validate_chair(
            _chair(thesis="x" * 1501, qualitativeKillCriteria=["a", "b", "c", "d"]),
            KNOWN,
        )
        self.assertIn("thesis", errors)
        self.assertIn("qualitativeKillCriteria", errors)
        bear, bear_errors = committee_schema.validate_bear(
            {"objections": [{"claim": "One", "refs": ["F1"]}], "thesisBreakers": ["Fail"], "severity": "fatal"},
            KNOWN,
        )
        self.assertEqual(bear_errors, [])
        self.assertEqual(bear["severity"], "fatal")


if __name__ == "__main__":
    unittest.main()
