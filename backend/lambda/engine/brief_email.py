"""Send a brief or an alert. The address is not written to the log."""

from __future__ import annotations

import logging
import os
from typing import Any

import brief
from mail_kit.build import build_mail
from mail_kit.model import Action, Delivery, Headline, Message, Section, Template

logger = logging.getLogger(__name__)


def send(
    document: dict[str, Any],
    records: Any,
    sender: Any | None,
    *,
    enabled: bool,
    recipient: str,
    from_address: str,
    now: str,
) -> dict[str, Any]:
    """Send once. A second call does not call the sender, even after a failed first call."""
    if not enabled or not recipient or not from_address:
        return {"sent": False, "reason": "disabled"}
    kind = "REBALANCE" if document.get("kind") == "rebalance" else "DAILY"
    row = records.get(f"BRIEF#{document['date']}", kind) or {}
    if row.get("sentAt") or row.get("sendStartedAt"):
        return {"sent": False, "reason": "already"}
    row.update({"pk": f"BRIEF#{document['date']}", "sk": kind, "sendStartedAt": now})
    records.put(row)
    try:
        message_id, error = _transmit(document, recipient, from_address, sender)
    except Exception as exc:
        row["sendError"] = type(exc).__name__
        records.put(row)
        raise
    if error:
        row["sendError"] = error
        records.put(row)
        return {"sent": False, "reason": "send_failed", "error": error}
    row["sentAt"] = now
    row["messageId"] = message_id
    records.put(row)
    return {"sent": True, "messageId": message_id}


def deliver(document: dict[str, Any], records: Any, now: str, *, sender: Any = None) -> dict[str, Any]:
    """Send with the stack settings and the email switch. A send error is reported, not raised."""
    import kill_switch

    recipient, from_address = addresses()
    try:
        return send(
            document,
            records,
            sender,
            enabled=kill_switch.is_enabled("briefEmailEnabled"),
            recipient=recipient,
            from_address=from_address,
            now=now,
        )
    except Exception as exc:
        logger.error("brief send failed date=%s error=%s", document.get("date"), type(exc).__name__)
        return {"sent": False, "reason": "send_failed", "error": type(exc).__name__}


def addresses() -> tuple[str, str]:
    """The recipient and the sender. Either is empty when the stack has not set it."""
    recipient = os.environ.get("BRIEF_RECIPIENT_EMAIL", "").strip()
    domain = os.environ.get("MAIL_SENDING_DOMAIN", "").strip()
    local = os.environ.get("BRIEF_FROM_LOCAL_PART", "").strip()
    return recipient, (f"{local}@{domain}" if domain and local else "")


def ses_sender(from_address: str, recipient: str) -> Any:
    """A sender that uses SES v2. The client is made only when a message is sent."""

    def _send(*, subject: str, text: str, html: str) -> str:
        import boto3

        body: dict[str, Any] = {"Text": {"Data": text, "Charset": "UTF-8"}}
        if html:
            body["Html"] = {"Data": html, "Charset": "UTF-8"}
        response = boto3.client("sesv2").send_email(
            FromEmailAddress=from_address,
            Destination={"ToAddresses": [recipient]},
            Content={"Simple": {"Subject": {"Data": subject, "Charset": "UTF-8"}, "Body": body}},
        )
        return str(response.get("MessageId") or "")

    return _send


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


def _transmit(document: dict[str, Any], recipient: str, from_address: str, sender: Any | None) -> tuple[str, str]:
    message, delivery = _digest(document, recipient, from_address)
    if sender is not None:
        built = build_mail(message, delivery)
        return str(sender(subject=built.subject, text=built.text, html=built.html or "") or ""), ""
    import mail_outbound

    result = mail_outbound.deliver(message, delivery)
    if result.ok:
        return result.ses_message_id, ""
    return "", result.error or result.skipped or "send_failed"


def _digest(document: dict[str, Any], recipient: str, from_address: str) -> tuple[Message, Delivery]:
    import mail_outbound

    blocks: list[Headline | Section | Action] = [Headline(str(document.get("headline") or "No action today"))]
    for title, lines in brief.sections(document):
        blocks.append(Section(title, tuple(str(line) for line in lines)))
    link = brief.dashboard_link()
    if link:
        blocks.append(Action("Open the dashboard", link))
    kind = str(document.get("kind") or "daily")
    message = Message(
        catalogue_id="fa.brief.daily",
        template=Template.DIGEST,
        brand="findingalpha",
        blocks=tuple(blocks),
        subject=brief.subject(document),
        job_id=f"{kind}-{document['date']}",
    )
    delivery = Delivery(
        from_address=from_address,
        from_name="Finding Alpha",
        to=(recipient,),
        environment=mail_outbound.environment_name(),
    )
    return message, delivery
