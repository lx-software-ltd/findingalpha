"""Email when a job fails or a breaker trips. The brief switch has to be on."""

from __future__ import annotations

import logging
from typing import Any
from zoneinfo import ZoneInfo

_HONG_KONG = ZoneInfo("Asia/Hong_Kong")

logger = logging.getLogger(__name__)


def notify(cause: str, subject: str, lines: list[str], records: Any) -> dict[str, Any]:
    """One message per cause per day. A switched-off brief sends nothing."""
    try:
        import brief_email
        import kill_switch
        import timeutil

        if not kill_switch.is_enabled("briefEmailEnabled"):
            return {"sent": False, "reason": "disabled"}
        recipient, sender_address = brief_email.addresses()
        hong_kong_day = timeutil.utc_now().astimezone(_HONG_KONG).date().isoformat()
        return brief_email.send_alert(
            cause,
            subject,
            lines,
            records,
            date=hong_kong_day,
            sender=brief_email.ses_sender(sender_address, recipient),
            enabled=True,
        )
    except Exception as exc:
        logger.warning("alert failed cause=%s error=%s", cause, type(exc).__name__)
        return {"sent": False, "reason": "failed"}
