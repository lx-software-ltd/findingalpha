"""Report a partner-key use. Fail open. An empty function name does nothing."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from typing import Any

from http_common import _log_event

Invoke = Callable[[str, dict[str, Any]], None]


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


def _invoke(function_name: str, payload: dict[str, Any]) -> None:
    import boto3
    from botocore.config import Config

    boto3.client(
        "lambda",
        config=Config(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
    ).invoke(
        FunctionName=function_name,
        InvocationType="Event",
        Payload=json.dumps(payload).encode("utf-8"),
    )


def report_partner_key_use(
    event: Mapping[str, Any],
    use: Mapping[str, Any],
    *,
    invoke: Invoke | None = None,
) -> None:
    """Queue one use report. The mailer decides whether a mail is due."""
    function_name = os.environ.get("PARTNER_KEY_NOTIFY_FUNCTION", "").strip()
    key_id = "".join(str(use.get("keyId") or "").split())
    if not function_name or not key_id:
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
        "kind": str(use.get("kind") or "allowed"),
        "product": str(use.get("product") or "findingalpha"),
        "userAgent": fields["userAgent"][:200],
        "requestId": fields["requestId"][:80],
    }
    caller = invoke or _invoke
    try:
        caller(function_name, payload)
    except Exception as exc:  # noqa: BLE001 — a missed report must not fail the request
        _log_event("warning", tag="partner_key_notify_failed", error=str(exc)[:200])
