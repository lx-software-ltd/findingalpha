"""A partner request reports the key id and does not call AWS when unset."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any
from unittest.mock import patch

from http_call import http_call
from test_public_api import _event, _key


class PartnerKeyNotifyTests(unittest.TestCase):
    def setUp(self) -> None:
        from partner_key_notify import _reported_at

        _reported_at.clear()

    def _calls(self, event: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        calls: list[dict[str, Any]] = []

        def invoke(name: str, payload: dict[str, Any]) -> None:
            del name
            calls.append(payload)

        with (
            patch.dict(os.environ, {"PARTNER_KEY_NOTIFY_FUNCTION": "notify-fn"}),
            patch("partner_key_notify._invoke", invoke),
        ):
            response = http_call(event)
        return response, calls

    def test_allowed_index_reports_the_key(self) -> None:
        response, calls = self._calls(_event("GET", "/v1/partner", key=_key()))
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["product"], "findingalpha")
        self.assertEqual(calls[0]["keyId"], "abc123")
        self.assertEqual(calls[0]["kind"], "allowed")
        self.assertNotIn("lxpk_", json.dumps(calls[0]))

    def test_unknown_write_reports_denied(self) -> None:
        response, calls = self._calls(_event("POST", "/v1/partner/missing", key=_key()))
        self.assertEqual(response["statusCode"], 403)
        self.assertEqual(calls[0]["kind"], "denied")
        self.assertEqual(calls[0]["reason"], "not_mirrored")

    def test_missing_key_and_unset_function_do_not_report(self) -> None:
        calls: list[dict[str, Any]] = []
        with patch("partner_key_notify._invoke", lambda name, payload: calls.append(payload)):
            missing = http_call(_event("GET", "/v1/partner"))
            allowed = http_call(_event("GET", "/v1/partner", key=_key()))
        self.assertEqual(missing["statusCode"], 401)
        self.assertEqual(allowed["statusCode"], 200)
        self.assertEqual(calls, [])

    def test_same_kind_waits_a_minute_and_another_kind_does_not(self) -> None:
        from partner_key_notify import report_partner_key_use

        calls: list[dict[str, Any]] = []
        use = {"keyId": "abc123", "kind": "allowed", "product": "findingalpha"}
        with patch.dict(os.environ, {"PARTNER_KEY_NOTIFY_FUNCTION": "notify-fn"}):
            report_partner_key_use({}, use, invoke=lambda _name, payload: calls.append(payload), now=0)
            report_partner_key_use({}, use, invoke=lambda _name, payload: calls.append(payload), now=30)
            report_partner_key_use(
                {},
                {**use, "kind": "write"},
                invoke=lambda _name, payload: calls.append(payload),
                now=30,
            )
            report_partner_key_use({}, use, invoke=lambda _name, payload: calls.append(payload), now=61)
        self.assertEqual([item["kind"] for item in calls], ["allowed", "write", "allowed"])
