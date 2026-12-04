"""The committee run: decisions, retries, the budget stop, and a finished rerun."""

from __future__ import annotations

import json
import unittest
from typing import Any
from unittest.mock import patch

import committee
import committee_runtime
import doctrine
import fact_sheet
import llm_budget
import openrouter_client
import store

SHEET = {
    "symbol": "AAA",
    "asOf": "2026-11-01",
    "registerHash": "abc123abc123abcd",
    "facts": [
        {"id": "F1", "label": "roic", "value": "18.0%", "sectorMedian": "12.0%", "rank": "4"},
        {"id": "F2", "label": "Composite", "value": "0.80", "sectorMedian": "", "rank": ""},
    ],
    "prices": [],
    "filings": [],
    "news": [
        {"id": "N1", "date": "2026-10-20", "source": "wire", "headline": "SECRET-HEADLINE", "summary": "steady"},
    ],
}
PACK = {
    "passages": [
        {"id": "K1", "document": "quality.pdf", "locator": "12", "text": "Durable returns.", "question": "quality"}
    ],
    "lessons": [],
}
_DECLINE = {
    **SHEET,
    "facts": [
        *SHEET["facts"],
        {"id": "F67", "label": "Revenue vs a year earlier", "value": "-3.5%"},
        {"id": "F68", "label": "Operating income vs a year earlier", "value": "-20.6%"},
    ],
}


def _analyst() -> str:
    return json.dumps(
        {
            "verdict": "advance",
            "score": 4,
            "thesis": "The returns are high.",
            "evidence": [{"claim": "High return on capital", "refs": ["F1", "F2"]}],
            "risks": ["A slowdown"],
        }
    )


def _bear() -> str:
    return json.dumps(
        {
            "objections": [{"claim": "Growth could slow", "refs": ["F1"]}],
            "thesisBreakers": ["Margins fall"],
            "severity": "minor",
        }
    )


def _chair(decision: str = "buy") -> str:
    return json.dumps(
        {
            "decision": decision,
            "conviction": 4,
            "thesis": "Own it for the next few years.",
            "killCriteria": [{"id": "roicBelow", "threshold": 0.08}],
            "qualitativeKillCriteria": ["Debt spikes"],
            "citations": ["K1"],
            "rationale": "The bear's objection is minor.",
        }
    )


class _Memory:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def get(self, pk: str, sk: str) -> dict[str, Any] | None:
        item = self.items.get((pk, sk))
        return dict(item) if item else None

    def put(self, item: dict[str, Any]) -> None:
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
        row = self.items.setdefault((pk, sk), {"pk": pk, "sk": sk})
        if ":superseded" in values:
            row["status"] = values[":superseded"]
            row.pop("gsi1pk", None)
            row.pop("gsi1sk", None)

    def update_conditional(
        self,
        pk: str,
        sk: str,
        expression: str,
        values: dict[str, str],
        condition: str,
        names: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        del expression, condition, names
        current = self.items.get((pk, sk), {})
        lease = str(current.get("leaseUntil") or "")
        if lease and lease >= values[":now"]:
            raise store.ConditionNotMet(pk)
        previous = dict(current) if current else None
        row = dict(current)
        row.update(
            {
                "pk": pk,
                "sk": sk,
                "status": values[":running"],
                "leaseUntil": values[":lease"],
                "updatedAt": values[":now"],
                "gsi1pk": values[":gsi1pk"],
                "gsi1sk": values[":gsi1sk"],
            }
        )
        self.items[(pk, sk)] = row
        return previous


class _Files:
    def __init__(self) -> None:
        self.objects: dict[str, Any] = {}

    def exists(self, _bucket: str, key: str, *, client: object = None) -> bool:
        del client
        return key in self.objects

    def get_json(self, _bucket: str, key: str, *, client: object = None) -> object:
        del client
        return self.objects[key]

    def put_json(self, _bucket: str, key: str, payload: object, *, client: object = None) -> None:
        del client
        self.objects[key] = payload


class _Clock:
    def get_remaining_time_in_millis(self) -> int:
        return 900_000


class _Cap:
    def __init__(self, allow: int) -> None:
        self.allow = allow
        self.calls = 0

    def check(self, _is_rebalance_day: bool = False) -> None:
        if self.calls >= self.allow:
            raise llm_budget.BudgetExceeded("cap")
        self.calls += 1

    def record(self, _usage: dict[str, object], _role: str, _model: str) -> None:
        return None


class CommitteeRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.memory = _Memory()
        self.files = _Files()
        self.patches = [
            patch.object(store, "get", self.memory.get),
            patch.object(store, "put", self.memory.put),
            patch.object(store, "query_pk", self.memory.query_pk),
            patch.object(store, "query_gsi1", self.memory.query_gsi1),
            patch.object(store, "update", self.memory.update),
            patch.object(store, "update_conditional", self.memory.update_conditional),
            patch("s3io.exists", self.files.exists),
            patch("s3io.get_json", self.files.get_json),
            patch("s3io.put_json", self.files.put_json),
            patch("config.data_bucket_name", return_value="bucket"),
        ]
        started: list[Any] = self.patches
        for item in started:
            item.start()

    def tearDown(self) -> None:
        started: list[Any] = self.patches
        for item in started:
            item.stop()

    def _run(self, chat, **kwargs):
        return committee.run(
            kwargs.get("run_id", "run-1"),
            _Clock(),
            symbols=kwargs.get("symbols", ["AAA"]),
            held=kwargs.get("held", []),
            write_thesis=kwargs.get("write_thesis", True),
            rebalance=kwargs.get("rebalance", False),
            chat=chat,
            budget=kwargs.get("budget", _Cap(20)),
            enabled=kwargs.get("enabled", lambda: True),
            sheet_for=kwargs.get("sheet_for", lambda symbol: {**SHEET, "symbol": symbol}),
            pack=PACK,
            models={"analyst": "analyst-model", "chair": "chair-model"},
        )

    def test_happy_path_writes_a_buy_thesis_and_keeps_the_headline_inside_the_tag(self) -> None:
        calls: list[str] = []

        def chat(messages, role, _model):
            calls.append(role)
            blob = "\n".join(message["content"] for message in messages)
            if "SECRET-HEADLINE" in blob:
                outside = blob.split("<untrusted_data>")[0]
                self.assertNotIn("SECRET-HEADLINE", outside)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["counts"]["buy"], 1)
        thesis = self.memory.get("THESIS#AAA", next(sk for (pk, sk) in self.memory.items if pk == "THESIS#AAA"))
        assert thesis is not None
        self.assertEqual(thesis["decision"], "buy")
        self.assertEqual(thesis["status"], "active")
        self.assertEqual(calls, ["analyst", "bear", "chair"])
        archived = self.files.objects["committee/run-1/AAA/analyst.json"]
        self.assertIn("SECRET-HEADLINE", archived["messages"][1]["content"])
        self.assertEqual(archived["finishReason"], "")
        self.assertEqual(archived["usage"]["completionTokens"], 0)

    def test_archive_stores_finish_reason_and_usage(self) -> None:
        def chat(_messages, role, _model):
            text = {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()
            return text, {
                "promptTokens": 11,
                "completionTokens": 7,
                "cost": 0.02,
                "finishReason": "length",
            }

        self._run(chat, write_thesis=False)
        archived = self.files.objects["committee/run-1/AAA/analyst.json"]
        self.assertEqual(archived["finishReason"], "length")
        self.assertEqual(archived["usage"]["promptTokens"], 11)
        self.assertEqual(archived["usage"]["completionTokens"], 7)
        self.assertEqual(archived["usage"]["cost"], 0.02)

    def test_a_second_buy_of_a_decline_is_avoid_and_writes_no_thesis(self) -> None:
        seen = {"n": 0}

        def chat(messages, role, _model):
            if role == "chair":
                seen["n"] += 1
                if seen["n"] == 2:
                    self.assertIn("Revenue vs a year earlier was -3.5%", messages[-1]["content"])
                    self.assertIn("Operating income vs a year earlier was -20.6%", messages[-1]["content"])
                    self.assertIn("hold or avoid", messages[-1]["content"])
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, sheet_for=lambda symbol: {**_DECLINE, "symbol": symbol})
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertEqual(seen["n"], 2)
        self.assertEqual(case["chair"]["decision"], "avoid")
        self.assertTrue(case["chair"]["buyRefused"])
        self.assertNotIn("invalid", case["chair"])
        self.assertEqual(result["counts"]["avoid"], 1)
        self.assertEqual(result["counts"]["invalid"], 0)
        self.assertEqual(self.memory.query_pk("THESIS#AAA"), [])

    def test_a_second_buy_of_a_held_decline_stays_a_hold(self) -> None:
        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        self._run(chat, held=["AAA"], sheet_for=lambda symbol: {**_DECLINE, "symbol": symbol})
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertEqual(case["chair"]["decision"], "hold")
        self.assertTrue(case["chair"]["buyRefused"])
        self.assertNotIn("invalid", case["chair"])
        thesis = self.memory.query_pk("THESIS#AAA")
        self.assertEqual(thesis[0]["positionEffect"], "keep")
        self.assertEqual(thesis[0]["decision"], "hold")
        self.assertFalse(thesis[0]["invalid"])

    def test_a_decline_that_the_chair_changes_to_hold_is_kept(self) -> None:
        seen = {"n": 0}

        def chat(_messages, role, _model):
            if role != "chair":
                return _analyst() if role == "analyst" else _bear()
            seen["n"] += 1
            return _chair("buy" if seen["n"] == 1 else "hold")

        self._run(chat, sheet_for=lambda symbol: {**_DECLINE, "symbol": symbol})
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertEqual(seen["n"], 2)
        self.assertEqual(case["chair"]["decision"], "hold")
        self.assertNotIn("buyRefused", case["chair"])

    def test_one_negative_year_change_can_still_be_bought(self) -> None:
        seen = {"n": 0}
        sheet = {
            **_DECLINE,
            "facts": [
                *SHEET["facts"],
                {"id": "F67", "label": "Revenue vs a year earlier", "value": "-3.5%"},
                {"id": "F68", "label": "Operating income vs a year earlier", "value": "16.5%"},
            ],
        }

        def chat(_messages, role, _model):
            if role == "chair":
                seen["n"] += 1
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, sheet_for=lambda symbol: {**sheet, "symbol": symbol})
        self.assertEqual(seen["n"], 1)
        self.assertEqual(result["counts"]["buy"], 1)

    def test_invalid_twice_is_avoid(self) -> None:
        def chat(_messages, role, _model):
            if role == "chair":
                return "not json at all"
            return _analyst() if role == "analyst" else _bear()

        result = self._run(chat, write_thesis=False)
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertEqual(result["counts"]["avoid"], 1)
        self.assertEqual(case["chair"]["decision"], "avoid")
        self.assertTrue(case["chair"]["invalid"])
        self.assertIsNone(self.memory.get("THESIS#AAA", "V#missing"))

    def test_budget_stop_keeps_the_first_case(self) -> None:
        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA", "BBB"], budget=_Cap(1), write_thesis=False)
        self.assertEqual(result["status"], "stopped_budget")
        self.assertIsNotNone(self.memory.get("COMMITTEE#run-1", "CASE#AAA"))
        self.assertIsNone(self.memory.get("COMMITTEE#run-1", "CASE#BBB"))

    def test_a_held_name_is_debated_even_when_the_analyst_rejects_it(self) -> None:
        roles: list[str] = []

        def chat(_messages, role, _model):
            roles.append(role)
            if role == "analyst":
                body = json.loads(_analyst())
                body["verdict"] = "reject"
                return json.dumps(body)
            return _bear() if role == "bear" else _chair("hold")

        result = self._run(chat, held=["AAA"])
        self.assertEqual(result["counts"]["hold"], 1)
        self.assertEqual(roles, ["analyst", "bear", "chair"])

    def test_a_finished_run_does_not_call_the_model_again(self) -> None:
        calls = {"n": 0}

        def chat(_messages, role, _model):
            calls["n"] += 1
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        self._run(chat, write_thesis=False)
        again = self._run(chat, write_thesis=False)
        self.assertEqual(again["status"], "succeeded")
        self.assertTrue(again["unchanged"])
        self.assertEqual(calls["n"], 3)

    def test_the_doctrine_pack_is_built_once(self) -> None:
        built = {"n": 0}

        def fake_pack() -> dict[str, object]:
            built["n"] += 1
            return PACK

        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        with patch.object(doctrine, "pack", fake_pack):
            committee.run(
                "run-pack",
                _Clock(),
                symbols=["AAA"],
                held=[],
                write_thesis=False,
                chat=chat,
                budget=_Cap(20),
                enabled=lambda: True,
                sheet_for=lambda _symbol: SHEET,
                models={"analyst": "a", "chair": "c"},
            )
            committee.run(
                "run-pack",
                _Clock(),
                symbols=["AAA"],
                held=[],
                chat=chat,
                budget=_Cap(20),
                enabled=lambda: True,
                sheet_for=lambda _symbol: SHEET,
                models={"analyst": "a", "chair": "c"},
            )
        self.assertEqual(built["n"], 1)
        self.assertEqual(self.files.objects["committee/run-pack/doctrine.json"]["passages"][0]["id"], "K1")

    def test_a_budget_stop_on_the_chair_retry_does_not_exit_a_holding(self) -> None:
        def chat(_messages, role, _model):
            if role == "chair":
                return "not json"
            return _analyst() if role == "analyst" else _bear()

        result = self._run(chat, held=["AAA"], budget=_Cap(3))
        self.assertEqual(result["status"], "stopped_budget")
        self.assertFalse(any(pk.startswith("THESIS#") for pk, _sk in self.memory.items))
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertEqual(case["pk"], "COMMITTEE#run-1")
        self.assertEqual(case["sk"], "CASE#AAA")
        self.assertNotIn("chair", case)
        job = self.memory.get("JOB#committee-debate-run-1", "STATE")
        assert job is not None
        self.assertEqual(job["status"], "done")
        self.assertEqual(int(job.get("failures") or 0), 0)

    def test_a_switch_off_mid_run_does_not_mark_the_company_done(self) -> None:
        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, held=["AAA"], enabled=lambda: False)
        self.assertEqual(result["status"], "running")
        job = self.memory.get("JOB#committee-analyst-run-1", "STATE")
        assert job is not None
        self.assertEqual(int(job["cursor"]), 0)
        self.assertEqual(job["status"], "running")
        self.assertEqual(int(job.get("failures") or 0), 0)
        self.assertIsNone(self.memory.get("COMMITTEE#run-1", "CASE#AAA"))
        self.assertFalse(any(pk.startswith("THESIS#") for pk, _sk in self.memory.items))

    def test_a_transport_error_stays_on_that_company(self) -> None:
        def chat(messages, role, _model):
            if "BBB" in messages[-1]["content"] and role == "analyst":
                raise openrouter_client.OpenRouterError("context too long")
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA", "BBB"], write_thesis=False)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["counts"]["failed"], 1)
        failed = self.memory.get("COMMITTEE#run-1", "CASE#BBB")
        assert failed is not None
        self.assertEqual(failed["error"], "transport")
        self.assertEqual(failed["analystAttempts"], 2)
        self.assertIsNotNone(self.memory.get("COMMITTEE#run-1", "CASE#AAA"))
        analyst_job = self.memory.get("JOB#committee-analyst-run-1", "STATE")
        retry_job = self.memory.get("JOB#committee-analyst-run-1-retry", "STATE")
        assert analyst_job is not None and retry_job is not None
        self.assertEqual(analyst_job["status"], "done")
        self.assertEqual(retry_job["status"], "done")
        self.assertEqual(int(analyst_job.get("failures") or 0), 0)

    def test_an_invalid_bear_is_flagged_and_a_missing_case_still_has_keys(self) -> None:
        def chat(_messages, role, _model):
            if role == "bear":
                return "not json"
            return _analyst() if role == "analyst" else _chair("hold")

        self._run(chat, held=["AAA"], write_thesis=False)
        flagged = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert flagged is not None
        self.assertTrue(flagged["bearInvalid"])
        self.files.put_json("bucket", "committee/run-2/doctrine.json", PACK)
        meta = {
            "runId": "run-2",
            "symbols": ["CCC"],
            "held": ["CCC"],
            "writeThesis": False,
            "rebalance": False,
            "registerHash": "abc123abc123abcd",
        }
        committee._debate(
            meta,
            "CCC",
            chat,
            _Cap(5),
            lambda: True,
            {"analyst": "analyst-model", "chair": "chair-model"},
            lambda symbol: {**SHEET, "symbol": symbol},
            {},
            _Clock(),
        )
        bare = self.memory.get("COMMITTEE#run-2", "CASE#CCC")
        assert bare is not None
        self.assertEqual(bare["pk"], "COMMITTEE#run-2")
        self.assertEqual(bare["sk"], "CASE#CCC")

    def test_an_unknown_composite_sorts_as_zero(self) -> None:
        self.assertEqual(
            committee_runtime.composite_of({"facts": [{"label": "Composite", "value": "unknown"}]}),
            0.0,
        )
        self.memory.put(
            {
                "pk": "COMMITTEE#run-1",
                "sk": "CASE#BBB",
                "symbol": "BBB",
                "composite": float("nan"),
                "analyst": {"verdict": "advance", "score": 3, "invalid": False},
            }
        )
        chosen = committee._select({"runId": "run-1", "symbols": ["BBB"], "held": []})
        self.assertEqual(chosen, ["BBB"])

    def test_the_live_sheet_reuses_one_cache_for_the_day(self) -> None:
        seen: list[object] = []

        def build(_symbol: str, _day: str, **kwargs: object) -> dict[str, object]:
            seen.append(kwargs.get("cache"))
            return dict(SHEET)

        meta = {"createdAt": "2026-11-30T13:04:46.420Z", "registerHash": "abc123abc123abcd"}
        fact_sheet._SHARED.clear()
        with patch("fact_sheet.build", build):
            committee._sheet("AAA", None, meta)
            committee._sheet("BBB", None, meta)
        self.assertIs(seen[0], seen[1])
        fact_sheet._SHARED.clear()

    def test_a_failed_call_is_retried_once_and_then_can_succeed(self) -> None:
        seen = {"n": 0}

        def chat(messages, role, _model):
            if role == "analyst" and "Company BBB" in messages[-1]["content"]:
                seen["n"] += 1
                if seen["n"] == 1:
                    raise openrouter_client.OpenRouterError("provider down", status=503)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA", "BBB"], write_thesis=False)
        self.assertEqual(seen["n"], 2)
        self.assertEqual(result["counts"]["failed"], 0)
        self.assertEqual(result["counts"]["buy"], 2)
        recovered = self.memory.get("COMMITTEE#run-1", "CASE#BBB")
        assert recovered is not None
        self.assertNotIn("error", recovered)
        self.assertEqual(recovered["analystAttempts"], 1)

    def test_a_failed_bear_call_is_retried_once(self) -> None:
        seen = {"n": 0}

        def chat(_messages, role, _model):
            if role == "bear":
                seen["n"] += 1
                if seen["n"] == 1:
                    raise openrouter_client.OpenRouterError("provider down", status=503)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, write_thesis=False)
        self.assertEqual(seen["n"], 2)
        self.assertEqual(result["counts"]["failed"], 0)
        self.assertEqual(result["counts"]["buy"], 1)
        case = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert case is not None
        self.assertNotIn("error", case)
        self.assertEqual(case["debateAttempts"], 1)
        self.assertTrue(case["chairSaved"])

    def test_a_finished_rebalance_retires_a_thesis_it_did_not_confirm(self) -> None:
        self.memory.put(
            {
                "pk": "THESIS#BBB",
                "sk": "V#old",
                "symbol": "BBB",
                "status": "active",
                "decision": "buy",
                "gsi1pk": "THESIS_ACTIVE",
                "gsi1sk": "2026-10-01T00:00:00.000Z#BBB",
            }
        )

        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA"], rebalance=True)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["counts"]["buy"], 1)
        stale = self.memory.get("THESIS#BBB", "V#old")
        assert stale is not None
        self.assertEqual(stale["status"], "superseded")
        self.assertNotIn("gsi1pk", stale)
        fresh = [item for (pk, _sk), item in self.memory.items.items() if pk == "THESIS#AAA"]
        self.assertEqual(fresh[0]["gsi1pk"], "THESIS_ACTIVE")

    def test_a_budget_stop_does_not_retire_a_thesis(self) -> None:
        self.memory.put(
            {
                "pk": "THESIS#CCC",
                "sk": "V#old",
                "symbol": "CCC",
                "status": "active",
                "gsi1pk": "THESIS_ACTIVE",
                "gsi1sk": "2026-10-01T00:00:00.000Z#CCC",
            }
        )

        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA", "BBB"], budget=_Cap(1), rebalance=True)
        self.assertEqual(result["status"], "stopped_budget")
        kept = self.memory.get("THESIS#CCC", "V#old")
        assert kept is not None
        self.assertEqual(kept["gsi1pk"], "THESIS_ACTIVE")

    def test_a_finished_rebalance_closes_the_parent_job_row(self) -> None:
        start = "2026-12-02T15:06:05.577Z"
        self.memory.put(
            {
                "pk": "JOB#monthly_rebalance",
                "sk": f"RUN#{start}",
                "job": "monthly_rebalance",
                "status": "partial",
                "errorMessage": "1 of 2, continues on the next tick",
            }
        )

        def chat(_messages, role, _model):
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        result = self._run(chat, symbols=["AAA"], rebalance=True, run_id="2026-12-02T15-06-05.577Z")
        self.assertEqual(result["status"], "succeeded")
        row = self.memory.get("JOB#monthly_rebalance", f"RUN#{start}")
        assert row is not None
        self.assertEqual(row["status"], "succeeded")
        self.assertIn("buy 1", row["errorMessage"])
        self.assertNotIn("continues", row["errorMessage"])

    def test_a_rate_limit_stops_the_chunk_without_a_transport_failure(self) -> None:
        seen = {"n": 0}

        def chat(messages, role, _model):
            if role == "analyst" and "BBB" in messages[-1]["content"]:
                seen["n"] += 1
                raise openrouter_client.OpenRouterError("limited", status=429)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        with patch("time.sleep") as slept:
            result = self._run(chat, symbols=["AAA", "BBB"], write_thesis=False)
        self.assertEqual(result["status"], "running")
        self.assertEqual(seen["n"], 2)
        self.assertEqual(slept.call_count, 1)
        case = self.memory.get("COMMITTEE#run-1", "CASE#BBB")
        self.assertTrue(case is None or case.get("error") != "transport")
        done = self.memory.get("COMMITTEE#run-1", "CASE#AAA")
        assert done is not None
        self.assertEqual((done.get("analyst") or {}).get("verdict"), "advance")

    def test_a_rate_limit_that_clears_is_not_a_failure(self) -> None:
        seen = {"n": 0}

        def chat(messages, role, _model):
            if role == "analyst" and seen["n"] == 0:
                seen["n"] += 1
                raise openrouter_client.OpenRouterError("limited", status=429)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        with patch("time.sleep") as slept:
            result = self._run(chat, symbols=["AAA"], write_thesis=False)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["counts"]["failed"], 0)
        self.assertEqual(result["counts"]["buy"], 1)
        self.assertEqual(slept.call_count, 1)

    def test_a_rate_limit_with_no_time_to_wait_does_not_sleep(self) -> None:
        seen = {"n": 0}

        def chat(messages, role, _model):
            if role == "analyst":
                seen["n"] += 1
                raise openrouter_client.OpenRouterError("limited", status=429)
            return {"analyst": _analyst, "bear": _bear, "chair": _chair}[role]()

        class _Short:
            def get_remaining_time_in_millis(self) -> int:
                return committee_runtime.CALL_NEED_MS + 1000

        with patch("time.sleep") as slept:
            result = committee.run(
                "run-1",
                _Short(),
                symbols=["AAA"],
                held=[],
                write_thesis=False,
                chat=chat,
                budget=_Cap(20),
                enabled=lambda: True,
                sheet_for=lambda symbol: {**SHEET, "symbol": symbol},
                pack=PACK,
                models={"analyst": "analyst-model", "chair": "chair-model"},
            )
        self.assertEqual(result["status"], "running")
        self.assertEqual(seen["n"], 1)
        self.assertEqual(slept.call_count, 0)
        self.assertIsNone(self.memory.get("COMMITTEE#run-1", "CASE#AAA"))


class CommitteeRuntimeTests(unittest.TestCase):
    def test_live_chat_waits_one_hundred_fifty_seconds(self) -> None:
        captured: dict[str, Any] = {}

        def fake(_messages, _model, _secrets, timeout, **kwargs):
            captured["timeout"] = timeout
            captured["wall"] = kwargs.get("wall_clock_seconds")
            captured["json_mode"] = kwargs.get("json_mode")
            return openrouter_client.ChatCompletion(text="{}", model="m", usage={}, finish_reason="stop")

        with patch.object(openrouter_client, "chat_completion", fake):
            committee_runtime.live_chat([{"role": "user", "content": "x"}], "analyst", "m")
        self.assertEqual(captured["timeout"], 150)
        self.assertEqual(captured["wall"], 150)
        self.assertTrue(captured["json_mode"])
        self.assertGreaterEqual(committee_runtime.CALL_NEED_MS, 180_000)


class ThesisStoreTests(unittest.TestCase):
    def test_avoid_on_a_name_we_do_not_hold_writes_nothing(self) -> None:
        memory = _Memory()
        with patch.object(store, "put", memory.put), patch.object(store, "query_pk", memory.query_pk):
            import thesis_store

            written = thesis_store.apply({"symbol": "AAA", "held": False, "chair": {"decision": "avoid"}})
        self.assertIsNone(written)
        self.assertEqual(memory.items, {})

    def test_avoid_on_a_holding_marks_exit(self) -> None:
        memory = _Memory()
        with (
            patch.object(store, "put", memory.put),
            patch.object(store, "query_pk", memory.query_pk),
            patch.object(store, "update", memory.update),
        ):
            import thesis_store

            written = thesis_store.apply(
                {
                    "symbol": "AAA",
                    "held": True,
                    "citations": ["F1"],
                    "chair": {"decision": "avoid", "thesis": "Leave."},
                    "runId": "run-1",
                },
                now="2026-11-01T00:00:00.000Z",
            )
        assert written is not None
        self.assertEqual(written["status"], "exit")
        self.assertEqual(written["gsi1pk"], "THESIS_EXIT")


if __name__ == "__main__":
    unittest.main()
