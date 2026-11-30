"""The committee OpenRouter client: the key, denial of retention, and retries."""

from __future__ import annotations

import io
import json
import unittest
from email.message import Message
from typing import Any
from unittest.mock import patch
from urllib import error as urlerror

import openrouter_client
import secrets_read


def req_headers(headers: object) -> list[tuple[str, str]]:
    if isinstance(headers, dict):
        return [(str(key), str(value)) for key, value in headers.items()]
    if not isinstance(headers, (list, tuple)):
        return []
    return [(str(item[0]), str(item[1])) for item in headers]


class _Resp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        return None


class OpenRouterTests(unittest.TestCase):
    def test_a_missing_key_is_not_configured(self) -> None:
        with patch.dict("os.environ", {"OPENROUTER_SECRET_ID": "findingalpha/openrouter"}, clear=False):
            with patch.object(secrets_read, "read_json_secret", side_effect=secrets_read.NotConfigured("x")):
                with self.assertRaises(openrouter_client.OpenRouterError) as caught:
                    openrouter_client.resolve_api_key(None)
        self.assertEqual(str(caught.exception), "not configured")

    def test_chat_completion_denies_retention_and_sends_attribution(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["headers"] = dict(req.header_items())
            return _Resp(
                json.dumps(
                    {
                        "model": "m",
                        "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5, "cost": 0.01},
                    }
                ).encode("utf-8")
            )

        with (
            patch.object(openrouter_client, "resolve_api_key", return_value="sk-test"),
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
        ):
            completion = openrouter_client.chat_completion(
                [{"role": "user", "content": "hi"}],
                "m",
                None,
                5,
                json_mode=True,
                temperature=0.2,
                max_tokens=20,
            )
        body = captured["body"]
        self.assertEqual(body["provider"], {"data_collection": "deny"})
        self.assertEqual(body["usage"], {"include": True})
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["reasoning"], {"effort": "none"})
        self.assertNotIn("reasoning_effort", body)
        headers = {key.lower(): value for key, value in req_headers(captured["headers"])}
        self.assertEqual(headers["x-openrouter-title"], "findingalpha")
        self.assertIn("findingalpha", headers["http-referer"])
        self.assertEqual(completion.usage["promptTokens"], 3)
        self.assertEqual(completion.usage["cost"], 0.01)
        self.assertEqual(completion.text, '{"ok": true}')

    def test_json_mode_off_does_not_send_reasoning(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _Resp(json.dumps({"model": "m", "choices": [{"message": {"content": "ok"}}]}).encode("utf-8"))

        with (
            patch.object(openrouter_client, "resolve_api_key", return_value="sk-test"),
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
        ):
            openrouter_client.chat_completion([{"role": "user", "content": "hi"}], "m", None, 5)
        self.assertNotIn("reasoning", captured["body"])
        self.assertNotIn("reasoning_effort", captured["body"])
        self.assertNotIn("response_format", captured["body"])

    def test_a_non_json_body_is_an_openrouter_error(self) -> None:
        with (
            patch.object(openrouter_client, "resolve_api_key", return_value="sk-test"),
            patch("openrouter_client.urlrequest.urlopen", lambda *_args, **_kwargs: _Resp(b"not-json")),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as caught:
                openrouter_client.chat_completion([{"role": "user", "content": "hi"}], "m", None, 5)
        self.assertEqual(str(caught.exception), "OpenRouter response is not JSON")

    def test_post_json_retries_429_without_mutating_the_provider(self) -> None:
        calls: dict[str, Any] = {"n": 0, "bodies": []}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            calls["bodies"].append(json.loads(req.data.decode("utf-8")))
            if calls["n"] == 1:
                headers = Message()
                headers["Retry-After"] = "1"
                raise urlerror.HTTPError(
                    req.full_url, 429, "Too Many Requests", headers, io.BytesIO(b'{"error":{"message":"rate limited"}}')
                )
            return _Resp(b'{"ok": true}')

        slept: list[float] = []
        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda seconds: slept.append(seconds)),
        ):
            text = openrouter_client.post_json(
                url="https://openrouter.ai/api/v1/chat/completions",
                api_key="sk-test",
                payload={"model": "m", "provider": {"data_collection": "deny"}},
                timeout=20,
            )
        self.assertEqual(calls["n"], 2)
        self.assertEqual(calls["bodies"][0]["provider"], calls["bodies"][1]["provider"])
        self.assertEqual(slept, [3.0])
        self.assertEqual(json.loads(text), {"ok": True})

    def test_post_json_does_not_retry_a_timeout(self) -> None:
        calls = {"n": 0}

        class Boom(_Resp):
            def read(self) -> bytes:
                raise TimeoutError("timed out")

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            return Boom(b"")

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as caught:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions", api_key="sk", payload={}, timeout=5
                )
        self.assertEqual(calls["n"], 1)
        self.assertIn("timed out", str(caught.exception))

    def test_post_json_refuses_a_url_that_is_not_the_chat_endpoint(self) -> None:
        def refuse(req, timeout=None):  # noqa: ARG001
            raise AssertionError("urlopen")

        with patch("openrouter_client.urlrequest.urlopen", refuse):
            for url in ("file:///etc/passwd", "https://example.com/chat"):
                with self.assertRaises(openrouter_client.OpenRouterError) as caught:
                    openrouter_client.post_json(url=url, api_key="sk", payload={}, timeout=5)
                self.assertIn("chat endpoint", str(caught.exception))

    def test_post_json_skips_a_retry_when_the_backoff_exceeds_the_timeout(self) -> None:
        calls = {"n": 0}

        def fake_urlopen(req, timeout=None):  # noqa: ARG001
            calls["n"] += 1
            headers = Message()
            headers["Retry-After"] = "30"
            raise urlerror.HTTPError(
                req.full_url, 429, "Too Many Requests", headers, io.BytesIO(b'{"error":{"message":"rate limited"}}')
            )

        with (
            patch("openrouter_client.urlrequest.urlopen", fake_urlopen),
            patch("openrouter_client.time.sleep", lambda *_a, **_k: None),
        ):
            with self.assertRaises(openrouter_client.OpenRouterError) as caught:
                openrouter_client.post_json(
                    url="https://openrouter.ai/api/v1/chat/completions",
                    api_key="sk",
                    payload={},
                    timeout=5,
                    max_retries=2,
                )
        self.assertEqual(calls["n"], 1)
        self.assertEqual(caught.exception.status, 429)

    def test_helpers_strip_fences_and_normalise_usage(self) -> None:
        self.assertEqual(openrouter_client.strip_code_fences('```json\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(openrouter_client.parse_json_object_text('note {"a": 1} thanks'), {"a": 1})
        self.assertEqual(
            openrouter_client.normalize_usage({"prompt_tokens": 2, "completion_tokens": 3, "cost": 1.5})["totalTokens"],
            5,
        )
        self.assertEqual(openrouter_client.strip_reasoning_blocks("<think>secret</think>answer"), "answer")
