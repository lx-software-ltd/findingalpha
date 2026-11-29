"""Post-mortems and proposals. An empty month does not call the model."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import monthly_review
import store

NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)


class ReviewTests(unittest.TestCase):
    def test_an_ended_thesis_becomes_a_note_and_an_open_proposal(self) -> None:
        thesis = {
            "pk": "THESIS#AAA",
            "sk": "V#1",
            "symbol": "AAA",
            "status": "exit",
            "decision": "avoid",
            "thesis": "It was a mistake.",
            "createdAt": "2026-11-20T00:00:00.000Z",
        }
        saved: list[dict] = []
        written: dict[str, bytes] = {}

        def chat(messages, role, _model):
            self.assertEqual(role, "review")
            if "post-mortem" in messages[-1]["content"]:
                self.assertIn("It was a mistake.", messages[-1]["content"])
                self.assertNotIn("It was a mistake.", messages[-1]["content"].split("<untrusted_data>")[0])
                return "The thesis failed. The return is unknown. One lesson: wait.", {
                    "cost": 0.01,
                    "promptTokens": 1,
                    "completionTokens": 1,
                }
            return json.dumps(
                {
                    "proposals": [
                        {"entryId": "roic", "change": "Raise the floor.", "reasoning": "The exit.", "citations": ["K1"]}
                    ]
                }
            ), {"cost": 0.01, "promptTokens": 1, "completionTokens": 1}

        with (
            patch.object(store, "scan_pk_prefix", return_value=[thesis]),
            patch.object(store, "put", lambda item: saved.append(item)),
            patch.object(store, "update"),
            patch.object(monthly_review, "_put_bytes", lambda _bucket, key, body: written.__setitem__(key, body)),
            patch("s3io.put_json"),
            patch("llm_budget.check"),
            patch("llm_budget.record"),
        ):
            result = monthly_review.run("review-1", chat=chat, enabled=lambda: True, now=NOW)
        self.assertEqual(result["postmortems"], 1)
        self.assertEqual(result["proposals"], 1)
        proposal = next(item for item in saved if str(item["pk"]).startswith("PROPOSAL#"))
        self.assertEqual(proposal["status"], "open")
        self.assertIn(b"unknown", next(iter(written.values())))

    def test_nothing_ended_writes_a_note_without_a_model_call(self) -> None:
        def chat(*_args):
            raise AssertionError("no model call")

        notes: list[str] = []
        with (
            patch.object(store, "scan_pk_prefix", return_value=[]),
            patch.object(store, "put"),
            patch.object(monthly_review, "_put_bytes", lambda _bucket, key, body: notes.append(key)),
            patch("s3io.put_json"),
        ):
            result = monthly_review.run("review-2", chat=chat, enabled=lambda: True, now=NOW)
        self.assertEqual(result["postmortems"], 0)
        self.assertTrue(notes[0].endswith("-review.md"))
