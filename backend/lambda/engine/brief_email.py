"""Send a brief or an alert. The address is not written to the log."""

from __future__ import annotations

import logging
from typing import Any

import brief

logger = logging.getLogger(__name__)


def send(
    document: dict[str, Any],
    records: Any,
    sender: Any,
    *,
    enabled: bool,
    recipient: str,
    from_address: str,
    now: str,
) -> dict[str, Any]:
    """Send once. A second call does not call the sender."""
    if not enabled or not recipient or not from_address:
        return {"sent": False, "reason": "disabled"}
    kind = "REBALANCE" if document.get("kind") == "rebalance" else "DAILY"
    row = records.get(f"BRIEF#{document['date']}", kind) or {}
    if row.get("sentAt") or row.get("sendStartedAt"):
        return {"sent": False, "reason": "already"}
    row.update({"pk": f"BRIEF#{document['date']}", "sk": kind, "sendStartedAt": now})
    records.put(row)
    message_id = sender(
        subject=brief.subject(document), text=brief.render_text(document), html=brief.render_html(document)
    )
    row["sentAt"] = now
    row["messageId"] = message_id
    records.put(row)
    logger.info("brief sent date=%s", document["date"])
    return {"sent": True, "messageId": message_id}


def send_alert(
    cause: str,
    subject: str,
    lines: list[str],
    records: Any,
    *,
    date: str,
    sender: Any,
    enabled: bool,
) -> dict[str, Any]:
    """One alert per cause per day. Obeys the email switch."""
    if not enabled:
        return {"sent": False, "reason": "disabled"}
    if records.get(f"ALERT#{date}", cause):
        return {"sent": False, "reason": "already"}
    records.put({"pk": f"ALERT#{date}", "sk": cause, "cause": cause})
    sender(subject=subject, text="\n".join(lines), html="")
    logger.info("alert sent cause=%s", cause)
    return {"sent": True}
