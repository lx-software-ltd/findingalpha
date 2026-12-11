"""Job-failed mail goes through the kit. Breaker mail does not."""

from __future__ import annotations

import logging
import os
import unittest
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path
from typing import Any
from unittest.mock import patch

import job_mail
from memory_records import MemoryRecords


class _Client:
    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    def send_email(self, **payload: Any) -> dict[str, str]:
        self.payloads.append(payload)
        return {"MessageId": "ses-job-1"}


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _parsed(payload: dict[str, Any]) -> EmailMessage:
    content = payload["Content"]
    assert isinstance(content, dict)
    raw = content["Raw"]
    assert isinstance(raw, dict)
    data = raw["Data"]
    assert isinstance(data, bytes)
    parsed = BytesParser(policy=policy.default).parsebytes(data)
    assert isinstance(parsed, EmailMessage)
    return parsed


class JobMailTest(unittest.TestCase):
    def setUp(self) -> None:
        self.env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
        }

    def test_a_failed_job_sends_the_kit_notice_once(self) -> None:
        records = MemoryRecords()
        client = _Client()
        moment = datetime(2026, 12, 4, 20, 30, tzinfo=timezone.utc)
        with (
            patch.dict(os.environ, self.env),
            patch("kill_switch.is_enabled", return_value=True),
            patch("timeutil.utc_now", return_value=moment),
        ):
            first = job_mail.notify_failed("prices", "RuntimeError", records, client=client)
            second = job_mail.notify_failed("prices", "RuntimeError", records, client=client)
        self.assertTrue(first["sent"])
        self.assertEqual(second["reason"], "already")
        self.assertEqual(len(client.payloads), 1)
        payload = client.payloads[0]
        self.assertEqual(payload["FromEmailAddress"], "brief@example.com")
        self.assertEqual(payload["Destination"]["ToAddresses"], ["owner@example.com"])
        self.assertIn("Raw", payload["Content"])
        parsed = _parsed(payload)
        self.assertEqual(str(parsed["Subject"]), "[Finding Alpha] Jobs: prices failed")
        self.assertIn("Finding Alpha", str(parsed["From"]))
        self.assertEqual(parsed["Auto-Submitted"], "auto-generated")
        self.assertIn("fa.job.failed", str(parsed["X-LX-Mail"]))
        body = parsed.get_body(preferencelist=("plain",))
        assert isinstance(body, EmailMessage)
        text = body.get_content()
        self.assertIn("The prices job failed.", text)
        self.assertIn("RuntimeError", text)

    def test_staging_prefixes_the_subject_and_keeps_the_recipient(self) -> None:
        records = MemoryRecords()
        client = _Client()
        env = {**self.env, "MAIL_ENVIRONMENT": "staging"}
        with patch.dict(os.environ, env), patch("kill_switch.is_enabled", return_value=True):
            result = job_mail.notify_failed("tick", "failed", records, client=client)
        self.assertTrue(result["sent"])
        payload = client.payloads[0]
        self.assertEqual(payload["Destination"]["ToAddresses"], ["owner@example.com"])
        parsed = _parsed(payload)
        self.assertTrue(str(parsed["Subject"]).startswith("[staging] [Finding Alpha] Jobs: tick failed"))

    def test_a_send_failure_does_not_raise(self) -> None:
        class _Boom:
            def send_email(self, **_payload: object) -> dict[str, str]:
                raise RuntimeError("AccessDenied")

        records = MemoryRecords()
        with patch.dict(os.environ, self.env), patch("kill_switch.is_enabled", return_value=True):
            result = job_mail.notify_failed("tick", "failed", records, client=_Boom())
        self.assertEqual(result["reason"], "send_failed")
        self.assertFalse(result["sent"])

    def test_the_log_names_the_catalogue_not_the_address(self) -> None:
        records = MemoryRecords()
        client = _Client()
        handler = _Capture()
        logger = logging.getLogger("mail_kit")
        logger.addHandler(handler)
        try:
            with patch.dict(os.environ, self.env), patch("kill_switch.is_enabled", return_value=True):
                job_mail.notify_failed("tick", "failed", records, client=client)
        finally:
            logger.removeHandler(handler)
        dumped = " ".join(record.getMessage() for record in handler.records)
        self.assertIn("fa.job.failed", dumped)
        self.assertIn("ses-job-1", dumped)
        self.assertIn('"to": 1', dumped)
        self.assertNotIn("owner@example.com", dumped)

    def test_breakers_still_call_cycle_alert(self) -> None:
        source = Path(__file__).resolve().parent / "breakers.py"
        text = source.read_text(encoding="utf-8")
        self.assertIn("cycle_alert.notify", text)
        self.assertIn("findingalpha breaker {name}", text)
        self.assertNotIn("job_mail", text)
        self.assertNotIn("fa.breaker", text)
        self.assertNotIn("mail_kit", text)


if __name__ == "__main__":
    unittest.main()
