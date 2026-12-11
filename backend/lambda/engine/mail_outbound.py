"""Send one kit message from Finding Alpha.

This stack is production unless ``MAIL_ENVIRONMENT`` is ``staging``.
Staging keeps internal recipients and prefixes the subject. The bare
address is what SES sees. Building and sending do not raise.
"""

from __future__ import annotations

import os
from typing import Any

from mail_kit.model import Delivery, Message
from mail_kit.send import SendResult, submit

_ses: Any = None


def is_production() -> bool:
    return os.environ.get("MAIL_ENVIRONMENT", "production").strip().lower() != "staging"


def environment_name() -> str:
    return "production" if is_production() else "staging"


def ses_client() -> Any:
    global _ses
    if _ses is None:
        import boto3

        _ses = boto3.client("sesv2")
    return _ses


def reset_ses_client_for_tests() -> None:
    global _ses
    _ses = None


def deliver(message: Message, delivery: Delivery, *, client: Any | None = None) -> SendResult:
    """Build and send. A bad message or a SES refusal is a result."""
    return submit(message, delivery, client=client or ses_client(), production=is_production())
