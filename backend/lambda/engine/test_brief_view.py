"""The daily brief from records, its rendering, and the compile and send jobs."""

from __future__ import annotations

import os
import unittest
from datetime import date
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from typing import Any
from unittest.mock import patch

import breakers
import brief
import brief_email
import brief_view
import holds
import ledger
import orders
import trading_jobs
from memory_records import MemoryRecords


def _records() -> MemoryRecords:
    records = MemoryRecords()
    ledger.open_account({"equity": "10000"}, records, "2026-11-01T00:00:00Z")
    ledger.snapshot("2026-11-30", records, {"equity": "10000", "gross": "0", "level": 1.0, "benchmarks": {}})
    ledger.snapshot("2026-12-03", records, {"equity": "10500", "gross": "0.5", "level": 1.0, "benchmarks": {}})
    orders.propose(
        [{"symbol": "AAA", "side": "buy", "quantity": 4, "reason": "rebalance"}],
        {"AAA": "AAA/V#1"},
        "hash",
        "rebalance",
        {"AAA": 105.0},
        records=records,
        batch_id="rebalance-1",
    )
    holds.create_for_batch("rebalance-1", records, today=date(2026, 12, 4))
    return records


class BriefViewTest(unittest.TestCase):
    def test_the_view_shows_weights_and_percentages_only(self) -> None:
        view = brief_view.build(_records(), "2026-12-03", theses=[])
        self.assertEqual(view["planned"][0]["symbol"], "AAA")
        self.assertEqual(view["planned"][0]["weight"], "4.00%")
        self.assertEqual(view["portfolio"]["returnSinceStart"], "5.00%")
        self.assertEqual(view["portfolio"]["returnThisMonth"], "5.00%")
        self.assertEqual(view["portfolio"]["benchmark"], "not measured yet")
        self.assertEqual(view["system"]["paperDays"], 2)
        text = brief.render_text(brief.compile("2026-12-03", "daily", view))
        self.assertIn("1 order planned", text)
        self.assertIn("AAA buy rebalance 4.00% of the book", text)
        self.assertNotIn("10500", text)

    def test_the_last_session_and_failures_are_reported(self) -> None:
        records = _records()
        records.put({"pk": "JOB#reconcile", "sk": "RUN#2026-12-04T04:30:00Z", "status": "failed", "errorMessage": "x"})
        breakers.trip("ledger_mismatch", "one share differs", {}, records, "2026-12-04")
        view = brief_view.build(records, "2026-12-07", theses=[])
        self.assertEqual(view["executed"], [{"symbol": "AAA", "side": "buy", "status": "held"}])
        self.assertEqual(view["system"]["failedJobs"], ["reconcile (x)"])
        self.assertEqual(view["system"]["breakers"], ["ledger_mismatch: one share differs"])

    def test_a_held_name_without_a_thesis_is_watched(self) -> None:
        records = _records()
        ledger.book_fills(
            [{"activity_type": "FILL", "id": "f1", "qty": "1", "price": "50", "side": "buy", "symbol": "SPY"}], records
        )
        view = brief_view.build(records, "2026-12-03", theses=[{"symbol": "AAA", "status": "active"}])
        self.assertEqual(view["watch"], ["SPY has no active thesis. The next rebalance sells it."])

    def test_a_day_after_no_session_has_no_brief(self) -> None:
        monday = date(2026, 12, 7)
        self.assertIsNone(brief_view.last_session(monday, is_session=lambda day: day.weekday() < 5))
        tuesday = date(2026, 12, 8)
        self.assertEqual(brief_view.last_session(tuesday, is_session=lambda day: True), "2026-12-07")

    def test_html_escapes_every_section(self) -> None:
        document = brief.compile(
            "2026-12-04",
            "rebalance",
            {"watch": ["<b>x</b>"], "rebalance": [{"kind": "entering", "symbol": "A&B", "text": "<script>"}]},
        )
        rendered = brief.render_html(document)
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("<b>x", rendered)
        self.assertIn("A&amp;B", rendered)

    def test_compiling_again_keeps_the_send_marks(self) -> None:
        records = MemoryRecords()
        document = brief.compile("2026-12-04", "daily", {})
        brief.store_brief(document, records)
        records.put({**(records.get("BRIEF#2026-12-04", "DAILY") or {}), "sentAt": "t", "messageId": "m"})
        brief.store_brief(document, records)
        row = records.get("BRIEF#2026-12-04", "DAILY") or {}
        self.assertEqual(row["sentAt"], "t")

    def test_a_failed_send_is_recorded_and_not_retried(self) -> None:
        records = MemoryRecords()
        document = brief.compile("2026-12-04", "daily", {})

        def _fail(**_kwargs: Any) -> str:
            raise RuntimeError("AccessDenied")

        env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
        }
        with patch.dict(os.environ, env), patch("kill_switch.is_enabled", return_value=True):
            first = brief_email.deliver(document, records, "t1", sender=_fail)
            second = brief_email.deliver(document, records, "t2", sender=_fail)
        self.assertEqual(first["reason"], "send_failed")
        self.assertEqual(second["reason"], "already")
        self.assertEqual((records.get("BRIEF#2026-12-04", "DAILY") or {})["sendError"], "RuntimeError")

    def test_without_a_sending_domain_nothing_is_sent(self) -> None:
        with patch.dict(os.environ, {"MAIL_SENDING_DOMAIN": "", "BRIEF_RECIPIENT_EMAIL": ""}):
            self.assertEqual(brief_email.addresses(), ("", ""))


class _Ses:
    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    def send_email(self, **payload: Any) -> dict[str, str]:
        self.payloads.append(payload)
        return {"MessageId": "msg-1"}


class BriefJobsTest(unittest.TestCase):
    def test_compile_then_send_once(self) -> None:
        records = _records()
        client = _Ses()

        with (
            patch("store.get", side_effect=records.get),
            patch("store.put", side_effect=records.put),
            patch("store.query_pk", side_effect=records.query_pk),
            patch("store.query_gsi1", return_value=[]),
            patch("brief_view.last_session", return_value="2026-12-03"),
            patch("mail_outbound.ses_client", return_value=client),
            patch("brief_email.addresses", return_value=("owner@example.com", "brief@example.com")),
            patch("kill_switch.is_enabled", return_value=True),
        ):
            compiled = trading_jobs.brief_compile({}, None)
            first = trading_jobs.brief_send({}, None)
            second = trading_jobs.brief_send({}, None)
        self.assertEqual(compiled["status"], "succeeded")
        self.assertEqual(compiled["planned"], 1)
        self.assertTrue(first["sent"])
        self.assertFalse(second["sent"])
        self.assertEqual(len(client.payloads), 1)
        parsed = BytesParser(policy=policy.default).parsebytes(client.payloads[0]["Content"]["Raw"]["Data"])
        self.assertEqual(str(parsed["Subject"]), "[Finding Alpha] Daily brief 2026-12-03: 1 order planned")

    def test_the_kit_brief_keeps_body_wording_and_kit_headers(self) -> None:
        records = MemoryRecords()
        document = brief.compile(
            "2026-12-04",
            "daily",
            {"planned": [{"symbol": "AAA", "side": "buy", "reason": "rebalance", "thesis": "Durable pricing power."}]},
        )
        client = _Ses()
        env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
            "ADMIN_WEB_ORIGIN": "https://admin.example.com",
        }
        with (
            patch.dict(os.environ, env),
            patch("kill_switch.is_enabled", return_value=True),
            patch("mail_outbound.ses_client", return_value=client),
        ):
            first = brief_email.deliver(document, records, "t1")
            second = brief_email.deliver(document, records, "t2")
        self.assertTrue(first["sent"])
        self.assertEqual(second["reason"], "already")
        payload = client.payloads[0]
        self.assertEqual(payload["FromEmailAddress"], "brief@example.com")
        self.assertEqual(payload["Destination"]["ToAddresses"], ["owner@example.com"])
        raw_message = BytesParser(policy=policy.default).parsebytes(payload["Content"]["Raw"]["Data"])
        assert isinstance(raw_message, EmailMessage)
        self.assertIn("Finding Alpha", str(raw_message["From"]))
        self.assertEqual(raw_message["Auto-Submitted"], "auto-generated")
        self.assertIn("fa.brief.daily", str(raw_message["X-LX-Mail"]))
        body = raw_message.get_body(preferencelist=("plain",))
        assert isinstance(body, EmailMessage)
        text = body.get_content()
        self.assertIn("1 order planned for the next session at 09:45 New York time", text)
        self.assertIn("AAA buy rebalance", text)
        self.assertIn("Durable pricing power.", text)
        self.assertIn("Sent automatically.", text)
        self.assertIn("fa.brief.daily", text)

    def test_a_kit_send_failure_is_recorded_and_not_retried(self) -> None:
        class _Boom:
            def send_email(self, **_payload: Any) -> dict[str, str]:
                raise RuntimeError("AccessDenied")

        records = MemoryRecords()
        document = brief.compile("2026-12-04", "daily", {})
        env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
        }
        with (
            patch.dict(os.environ, env),
            patch("kill_switch.is_enabled", return_value=True),
            patch("mail_outbound.ses_client", return_value=_Boom()),
        ):
            first = brief_email.deliver(document, records, "t1")
            second = brief_email.deliver(document, records, "t2")
        self.assertEqual(first["reason"], "send_failed")
        self.assertEqual(second["reason"], "already")
        self.assertEqual((records.get("BRIEF#2026-12-04", "DAILY") or {})["sendError"], "RuntimeError")

    def test_staging_prefixes_the_brief_subject_and_keeps_the_recipient(self) -> None:
        records = MemoryRecords()
        document = brief.compile("2026-12-04", "daily", {})
        client = _Ses()
        env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
            "MAIL_ENVIRONMENT": "staging",
        }
        with (
            patch.dict(os.environ, env),
            patch("kill_switch.is_enabled", return_value=True),
            patch("mail_outbound.ses_client", return_value=client),
        ):
            result = brief_email.deliver(document, records, "t1")
        self.assertTrue(result["sent"])
        self.assertEqual(client.payloads[0]["Destination"]["ToAddresses"], ["owner@example.com"])
        parsed = BytesParser(policy=policy.default).parsebytes(client.payloads[0]["Content"]["Raw"]["Data"])
        self.assertTrue(
            str(parsed["Subject"]).startswith("[staging] [Finding Alpha] Daily brief 2026-12-04: no action")
        )

    def test_send_fails_when_the_brief_was_not_compiled(self) -> None:
        with patch("store.get", return_value=None), patch("brief_view.last_session", return_value="2026-12-03"):
            result = trading_jobs.brief_send({}, None)
        self.assertEqual(result["error"], "brief missing")


if __name__ == "__main__":
    unittest.main()
