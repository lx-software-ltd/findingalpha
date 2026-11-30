"""OpenRouter chat calls for the committee.

The key is the ``findingalpha`` field of ``OPENROUTER_SECRET_ID``. Every call
sends ``provider.data_collection: deny`` and the attribution headers from the
committee contract. Tools, images, and fallback-model walking are out of scope.
"""

from __future__ import annotations

import http.client
import json
import logging
import math
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any
from urllib import error as urlerror
from urllib import request as urlrequest

import secrets_read

DEFAULT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
_RETRYABLE_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})
_MAX_RETRIES_DEFAULT = 2
_MAX_RETRY_SLEEP_SECONDS = 20.0
_MIN_RETRY_REMAINING_SECONDS = 1.0
_TRANSIENT_READ_ERRORS = (
    http.client.IncompleteRead,
    http.client.RemoteDisconnected,
    ConnectionResetError,
    BrokenPipeError,
)
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think>.*\Z", re.DOTALL | re.IGNORECASE)


class OpenRouterError(RuntimeError):
    """Transport or API failure talking to OpenRouter."""

    def __init__(self, message: str, *, status: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


@dataclass
class ChatCompletion:
    text: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    finish_reason: str = ""

    @property
    def cost_usd(self) -> float:
        value = self.usage.get("cost")
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def resolve_api_key(secrets_client: Any) -> str:
    """The ``findingalpha`` field. A missing secret or field is ``not configured``."""
    secret_id = os.environ.get("OPENROUTER_SECRET_ID", "").strip()
    if not secret_id:
        raise OpenRouterError("not configured")
    try:
        payload = secrets_read.read_json_secret(secret_id, ("findingalpha",), client=secrets_client)
    except secrets_read.NotConfigured as exc:
        raise OpenRouterError("not configured") from exc
    key = str(payload.get("findingalpha") or "").strip()
    if not key:
        raise OpenRouterError("not configured")
    return key


def chat_completion(
    messages: list[dict[str, Any]],
    model: str,
    secrets_client: Any,
    timeout: int,
    json_mode: bool = False,
    temperature: float | None = None,
    max_tokens: int | None = None,
    deny_data_collection: bool = True,
    max_retries: int = _MAX_RETRIES_DEFAULT,
    wall_clock_seconds: float | None = None,
) -> ChatCompletion:
    """POST one chat completion and return the assistant text plus usage."""
    if not str(model or "").strip():
        raise OpenRouterError("not configured")
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "usage": {"include": True},
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
        # Large 4 always reasons and default effort is high. OpenRouter's
        # nested reasoning.effort for this model is only high|none; "low" is
        # ignored and thinking still fills max_tokens. The native knob is
        # reasoning_effort. none is rejected. Tokens still count against
        # max_tokens, so low must leave room for the JSON object.
        payload["reasoning_effort"] = "low"
    if deny_data_collection:
        payload["provider"] = {"data_collection": "deny"}
    raw = post_json(
        url=DEFAULT_ENDPOINT,
        api_key=resolve_api_key(secrets_client),
        payload=payload,
        timeout=timeout,
        max_retries=max_retries,
        wall_clock_seconds=wall_clock_seconds,
    )
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OpenRouterError("OpenRouter response is not JSON") from exc
    if not isinstance(body, dict):
        raise OpenRouterError("OpenRouter response is not an object")
    choice = (body.get("choices") or [{}])[0]
    finish = choice.get("finish_reason") if isinstance(choice, dict) else ""
    return ChatCompletion(
        text=extract_message_text(body),
        model=str(body.get("model") or model),
        usage=normalize_usage(body.get("usage")),
        raw=body,
        finish_reason=str(finish or ""),
    )


def _http_header_value(value: str) -> str:
    cleaned = value.replace("\r", " ").replace("\n", " ").replace("\u2014", "-").replace("\u2013", "-")
    return cleaned.encode("latin-1", "replace").decode("latin-1")


def attribution_headers() -> dict[str, str]:
    """Headers from ``contracts/committee.json``, not from the billing catalog."""
    import committee_contract

    doc = committee_contract.load()
    title = _http_header_value(str(doc.get("appTitle") or ""))
    return {
        "HTTP-Referer": _http_header_value(str(doc.get("appUrl") or "")),
        "X-OpenRouter-Title": title,
        "X-Title": title,
    }


def _retry_sleep_seconds(attempt: int, *, status: int | None, retry_after: float | None) -> float:
    base = 3.0 if status == 429 else 1.5
    exponential = min(_MAX_RETRY_SLEEP_SECONDS, base * (2 ** (attempt - 1)))
    if retry_after is not None and retry_after > 0:
        return min(_MAX_RETRY_SLEEP_SECONDS, max(exponential, retry_after))
    return exponential


def _retry_after_seconds(exc: urlerror.HTTPError) -> float | None:
    headers = getattr(exc, "headers", None)
    if headers is None:
        return None
    try:
        raw = str(headers.get("Retry-After") or headers.get("retry-after") or "").strip()
    except Exception:
        return None
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


def _clock() -> float:
    """Retry budget. ``perf_counter`` so a test that patches ``time.monotonic`` is left alone."""
    return time.perf_counter()


def _can_retry(*, deadline: float, sleep_s: float) -> bool:
    return _clock() + max(0.0, sleep_s) + _MIN_RETRY_REMAINING_SECONDS < deadline


def _close_http_error(exc: Any) -> None:
    close = getattr(exc, "close", None)
    if callable(close):
        close()


def _read_http_error(exc: Any) -> bytes:
    try:
        if getattr(exc, "fp", None) is None:
            return b""
        data = exc.read()
        return data or b""
    finally:
        _close_http_error(exc)


def _require_chat_endpoint(url: str) -> None:
    """Only the fixed chat URL. ``urlopen`` also accepts ``file://``."""
    if url != DEFAULT_ENDPOINT:
        raise OpenRouterError("OpenRouter URL is not the chat endpoint")


def _read_plain(req: Any, sock_timeout: int) -> str:
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    resp = urlrequest.urlopen(req, timeout=sock_timeout)  # noqa: S310 # nosec B310
    try:
        raw = resp.read()
    finally:
        close = getattr(resp, "close", None)
        if callable(close):
            close()
    if isinstance(raw, str):
        return raw
    return bytes(raw).decode("utf-8")


def _read_http_response(req: Any, sock_timeout: int, deadline: float | None) -> str:
    """Read one response. A deadline aborts a socket that stays busy."""
    if deadline is None:
        return _read_plain(req, sock_timeout)
    remaining = deadline - _clock()
    if remaining <= 0:
        raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
    bounded = max(1, min(int(sock_timeout), max(1, math.ceil(remaining))))
    box: dict[str, Any] = {}

    def _worker() -> None:
        resp = None
        try:
            # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
            resp = urlrequest.urlopen(req, timeout=bounded)  # noqa: S310 # nosec B310
            box["resp"] = resp
            raw = resp.read()
            box["body"] = raw.encode("utf-8") if isinstance(raw, str) else raw
        except Exception as exc:
            box["exc"] = exc
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    logging.getLogger(__name__).debug("suppressed", exc_info=True)

    thread = threading.Thread(target=_worker, name="openrouter-read", daemon=True)
    thread.start()
    while thread.is_alive():
        remaining = deadline - _clock()
        if remaining <= 0:
            resp = box.get("resp")
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    logging.getLogger(__name__).debug("suppressed", exc_info=True)
            thread.join(0.25)
            raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
        thread.join(min(0.25, max(0.01, remaining)))
    if box.get("exc") is not None:
        raise box["exc"]
    body = box.get("body") or b""
    return body if isinstance(body, str) else bytes(body).decode("utf-8")


def post_json(
    *,
    url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout: int,
    max_retries: int = _MAX_RETRIES_DEFAULT,
    wall_clock_seconds: float | None = None,
) -> str:
    """POST JSON. Retry a truncated read or a retryable status. Do not retry a timeout."""
    _require_chat_endpoint(url)
    deadline = _clock() + max(1.0, float(timeout))
    hard_deadline: float | None = None
    if wall_clock_seconds is not None:
        if wall_clock_seconds <= 0:
            raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
        hard_deadline = _clock() + float(wall_clock_seconds)
    attempt = 0
    while True:
        if attempt == 0:
            req_timeout = max(1, int(timeout))
        else:
            remaining = deadline - _clock()
            if remaining <= 0:
                raise OpenRouterError("OpenRouter request timed out: retry budget exhausted")
            req_timeout = max(1, int(remaining))
        req = urlrequest.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                **attribution_headers(),
            },
        )
        try:
            remaining_s = deadline - _clock()
            if remaining_s <= 0:
                raise OpenRouterError("OpenRouter request timed out: retry budget exhausted")
            if hard_deadline is not None and hard_deadline - _clock() <= 0:
                raise OpenRouterError("OpenRouter request timed out: wall-clock budget exhausted")
            sock_timeout = req_timeout if attempt == 0 else max(1, min(int(req_timeout), max(1, int(remaining_s))))
            return _read_http_response(req, sock_timeout, hard_deadline)
        except urlerror.HTTPError as exc:
            try:
                body = _read_http_error(exc).decode("utf-8", errors="replace")
            except Exception:
                body = ""
            if exc.code in _RETRYABLE_STATUSES and attempt < max_retries:
                sleep_s = _retry_sleep_seconds(attempt + 1, status=exc.code, retry_after=_retry_after_seconds(exc))
                if _can_retry(deadline=deadline, sleep_s=sleep_s):
                    attempt += 1
                    time.sleep(sleep_s)
                    continue
            preview = body.replace("\n", " ").strip()
            if len(preview) > 500:
                preview = f"{preview[:500]}..."
            detail = f": {preview}" if preview else ""
            raise OpenRouterError(
                f"OpenRouter request failed with status {exc.code}{detail}",
                status=exc.code,
                body=body,
            ) from exc
        except urlerror.URLError as exc:
            sleep_s = _retry_sleep_seconds(attempt + 1, status=None, retry_after=None)
            if attempt < max_retries and _can_retry(deadline=deadline, sleep_s=sleep_s):
                attempt += 1
                time.sleep(sleep_s)
                continue
            raise OpenRouterError(f"OpenRouter request transport error: {exc.reason}") from exc
        except _TRANSIENT_READ_ERRORS as exc:
            sleep_s = _retry_sleep_seconds(attempt + 1, status=None, retry_after=None)
            if attempt < max_retries and _can_retry(deadline=deadline, sleep_s=sleep_s):
                attempt += 1
                time.sleep(sleep_s)
                continue
            raise OpenRouterError(f"OpenRouter response was truncated: {exc}") from exc
        except TimeoutError as exc:
            raise OpenRouterError(f"OpenRouter request timed out: {exc}") from exc


def extract_message_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise OpenRouterError("OpenRouter response choices are missing")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise OpenRouterError("OpenRouter response message is missing")
    text = _content_to_text(message.get("content"))
    if text.strip():
        return text
    for key in ("reasoning", "reasoning_content"):
        extra = _content_to_text(message.get(key))
        if extra.strip():
            return extra
    return text


def _content_to_text(content: Any) -> str:
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str) and item:
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content or "")


def strip_reasoning_blocks(text: str) -> str:
    cleaned = _THINK_BLOCK_RE.sub("", text or "")
    return _THINK_OPEN_RE.sub("", cleaned).strip()


def strip_code_fences(text: str) -> str:
    return strip_reasoning_blocks(text).removeprefix("```json").removeprefix("```").removesuffix("```").strip()


def escape_raw_controls_in_json_strings(text: str) -> str:
    out: list[str] = []
    in_string = False
    escaped = False
    for ch in text:
        if not in_string:
            if ch == '"':
                in_string = True
            out.append(ch)
            continue
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_string = False
            out.append(ch)
            continue
        if ch == "\n":
            out.append("\\n")
            continue
        if ch == "\r":
            out.append("\\r")
            continue
        if ch == "\t":
            out.append("\\t")
            continue
        if ord(ch) < 32:
            out.append(f"\\u{ord(ch):04x}")
            continue
        out.append(ch)
    return "".join(out)


def parse_json_object_text(text: str) -> dict[str, Any]:
    """Parse assistant text. Tolerates a fence and prose around the object."""
    cleaned = strip_code_fences(text)
    candidates = [cleaned]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        candidates.append(cleaned[start : end + 1])
    last_error: json.JSONDecodeError | None = None
    for candidate in candidates:
        for blob in (candidate, escape_raw_controls_in_json_strings(candidate)):
            try:
                parsed = json.loads(blob)
            except json.JSONDecodeError as exc:
                last_error = exc
                continue
            if isinstance(parsed, str):
                try:
                    parsed = json.loads(parsed)
                except json.JSONDecodeError as exc:
                    last_error = exc
                    continue
            if isinstance(parsed, dict):
                return parsed
            raise OpenRouterError("Model response payload is not an object")
    if start < 0 or end <= start:
        raise OpenRouterError("Model response is not a JSON object") from None
    raise OpenRouterError("Model response is not valid JSON") from last_error


def normalize_usage(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"promptTokens": 0, "completionTokens": 0, "totalTokens": 0, "cost": 0.0}
    prompt = _as_int(raw.get("prompt_tokens"))
    completion = _as_int(raw.get("completion_tokens"))
    total = _as_int(raw.get("total_tokens")) or (prompt + completion)
    cost_raw = raw.get("cost")
    cost = float(cost_raw) if isinstance(cost_raw, (int, float)) and not isinstance(cost_raw, bool) else 0.0
    return {
        "promptTokens": prompt,
        "completionTokens": completion,
        "totalTokens": total,
        "cost": round(cost, 6),
    }


def _as_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)
