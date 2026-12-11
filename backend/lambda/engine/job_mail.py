"""Job-failed notices through the mail kit. Breaker trips do not use this."""

from __future__ import annotations

import logging
from typing import Any
from zoneinfo import ZoneInfo

from mail_kit.model import Delivery, Headline, Message, Quote, Severity, Template
from mail_kit.subjects import internal_subject

_HONG_KONG = ZoneInfo("Asia/Hong_Kong")

logger = logging.getLogger(__name__)


def notify_failed(job: str, detail: str, records: Any, *, client: Any | None = None) -> dict[str, Any]:
    """One kit notice per job per Hong Kong day. A switched-off brief sends nothing."""
    try:
        import brief_email
        import kill_switch
        import mail_outbound
        import timeutil

        if not kill_switch.is_enabled("briefEmailEnabled"):
            return {"sent": False, "reason": "disabled"}
        recipient, from_address = brief_email.addresses()
        if not recipient or not from_address:
            return {"sent": False, "reason": "disabled"}
        hong_kong_day = timeutil.utc_now().astimezone(_HONG_KONG).date().isoformat()
        cause = f"job-{job}"
        if records.get(f"ALERT#{hong_kong_day}", cause):
            return {"sent": False, "reason": "already"}
        records.put({"pk": f"ALERT#{hong_kong_day}", "sk": cause, "cause": cause})
        message = Message(
            catalogue_id="fa.job.failed",
            template=Template.NOTICE,
            brand="findingalpha",
            blocks=(Headline(f"The {job} job failed."), Quote(detail or job)),
            subject=internal_subject("Finding Alpha", "Jobs", f"{job} failed"),
            severity=Severity.FAILURE,
            area="Jobs",
            job_id=cause,
        )
        delivery = Delivery(
            from_address=from_address,
            from_name="Finding Alpha",
            to=(recipient,),
            environment=mail_outbound.environment_name(),
        )
        result = mail_outbound.deliver(message, delivery, client=client)
        if not result.ok:
            return {"sent": False, "reason": "send_failed"}
        return {"sent": True}
    except Exception as exc:
        logger.warning("job mail failed job=%s error=%s", job, type(exc).__name__)
        return {"sent": False, "reason": "failed"}
