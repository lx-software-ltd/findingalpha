"""Report a partner-key use. Fail open. An empty function name does nothing."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from typing import Any

from http_common import _log_event

Invoke = Callable[[str, dict[str, Any]], None]
_KINDS = frozenset({"allowed", "write", "denied"})
_SKIP_SECONDS = 60.0
_reported_at: dict[tuple[str, str], float] = {}
_client: Any = None


def _fields(event: Mapping[str, Any]) -> dict[str, str]:
    request = event.get("requestContext")
    request = request if isinstance(request, Mapping) else {}
    http = request.get("http")
    http = http if isinstance(http, Mapping) else {}
    identity = request.get("identity")
    identity = identity if isinstance(identity, Mapping) else {}
    return {
        "method": str(http.get("method") or event.get("httpMethod") or ""),
        "path": str(http.get("path") or event.get("path") or ""),
        "sourceIp": str(http.get("sourceIp") or identity.get("sourceIp") or ""),
        "userAgent": str(http.get("userAgent") or identity.get("userAgent") or ""),
        "requestId": str(request.get("requestId") or ""),
    }


def _already_reported(key_id: str, kind: str, now: float | None) -> bool:
    clock = time.monotonic() if now is None else now
    stamp = _reported_at.get((key_id, kind))
    if stamp is not None and clock - stamp < _SKIP_SECONDS:
        return True
    _reported_at[(key_id, kind)] = clock
    if len(_reported_at) > 256:
        cutoff = clock - _SKIP_SECONDS
        for item in [key for key, seen in _reported_at.items() if seen < cutoff]:
            del _reported_at[item]
    return False


def _lambda_client() -> Any:
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        # standard mode counts the first call, so max_attempts 1 does not retry.
        _client = boto3.client(
            "lambda",
            config=Config(
                connect_timeout=2,
                read_timeout=2,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )
    return _client


def _invoke(function_name: str, payload: dict[str, Any]) -> None:
    _lambda_client().invoke(
        FunctionName=function_name,
        InvocationType="Event",
        Payload=json.dumps(payload).encode("utf-8"),
    )


def report_partner_key_use(
    event: Mapping[str, Any],
    use: Mapping[str, Any],
    *,
    invoke: Invoke | None = None,
    now: float | None = None,
) -> None:
    """Queue one use report. The same key and kind wait a minute in this container."""
    function_name = os.environ.get("PARTNER_KEY_NOTIFY_FUNCTION", "").strip()
    key_id = "".join(str(use.get("keyId") or "").split())
    if not function_name or not key_id:
        return
    kind = str(use.get("kind") or "allowed")
    if kind not in _KINDS:
        kind = "allowed"
    if _already_reported(key_id, kind, now):
        return
    fields = _fields(event)
    payload = {
        "keyId": key_id[:350],
        "label": str(use.get("label") or "")[:200],
        "scopes": use.get("scopes") or "",
        "reason": str(use.get("reason") or "")[:200],
        "sourceIp": fields["sourceIp"][:80],
        "path": str(use.get("path") or fields["path"])[:300],
        "pathClass": "partner",
        "method": str(use.get("method") or fields["method"])[:16],
        "kind": kind,
        "product": str(use.get("product") or "findingalpha"),
        "userAgent": fields["userAgent"][:200],
        "requestId": fields["requestId"][:80],
    }
    caller = invoke or _invoke
    try:
        caller(function_name, payload)
    except Exception as exc:  # noqa: BLE001 — a missed report must not fail the request
        _log_event("warning", tag="partner_key_notify_failed", error=str(exc)[:200])
