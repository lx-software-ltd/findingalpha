"""Safety breakers. A read error blocks orders."""

from __future__ import annotations

from typing import Any

SCOPES = {
    "ledger_mismatch": "all",
    "data_stale": "all",
    "order_rejects": "all",
    "exposure_breach": "buys",
    "drawdown_halt": "buys",
    "job_failures": "all",
}

_WATCHED_JOBS = frozenset({"reconcile", "daily_check", "execute_holds"})


class BreakerError(Exception):
    """An unknown breaker, or a reset the cause does not allow."""


def trip(name: str, reason: str, details: dict[str, Any], records: Any, now: str, alert: Any = None) -> dict[str, Any]:
    """Trip once. A second trip leaves the stored row unchanged."""
    _known(name)
    current = _get(records, name)
    if current and current.get("tripped"):
        return current
    history = list((current or {}).get("history") or [])
    history.append({"at": now, "reason": reason})
    item = {
        "pk": f"BREAKER#{name}",
        "sk": "STATE",
        "name": name,
        "tripped": True,
        "scope": SCOPES[name],
        "trippedAt": now,
        "reason": reason,
        "details": details,
        "resetAt": "",
        "resetBy": "",
        "resetNote": "",
        "history": history[-20:],
    }
    records.put(item)
    if alert is not None:
        alert(f"breaker {name}", [reason])
    else:
        import cycle_alert

        cycle_alert.notify(f"breaker-{name}", f"findingalpha breaker {name}", [reason], records)
    return item


def blocking(side: str, records: Any) -> list[str]:
    """Tripped breakers that block this side. A read error is ``unreadable``."""
    try:
        names = []
        for name, scope in SCOPES.items():
            row = _get(records, name)
            if row and row.get("tripped") and (scope == "all" or side == "buy"):
                names.append(name)
        return names
    except Exception:
        return ["unreadable"]


def can_reset(name: str, facts: dict[str, Any]) -> tuple[bool, str]:
    """Whether the cause in the breaker table has cleared."""
    _known(name)
    checks = {
        "ledger_mismatch": (bool(facts.get("reconcile_clean")), "the newest reconcile is not clean"),
        "data_stale": (bool(facts.get("ingest_complete")), "the newest ingest is not complete"),
        "order_rejects": (bool(facts.get("reasons_read")), "the owner has not read the reasons"),
        "exposure_breach": (bool(facts.get("exposure_within_level")), "exposure is still above the level"),
        "drawdown_halt": (True, ""),
        "job_failures": (bool(facts.get("job_succeeded")), "the newest run did not succeed"),
    }
    allowed, why = checks[name]
    return allowed, "" if allowed else why


def reset(name: str, user_sub: str, note: str, records: Any, facts: dict[str, Any], now: str) -> dict[str, Any]:
    """Clear a tripped breaker. The note has to say why."""
    allowed, why = can_reset(name, facts)
    if len(note.strip()) < 10:
        raise BreakerError("note")
    if not allowed:
        raise BreakerError(why)
    current = _get(records, name) or {}
    current.update(
        {
            "pk": f"BREAKER#{name}",
            "sk": "STATE",
            "tripped": False,
            "resetAt": now,
            "resetBy": user_sub,
            "resetNote": note.strip(),
        }
    )
    records.put(current)
    records.put(
        {"pk": "AUDIT#breaker", "sk": f"RESET#{now}#{name}", "name": name, "by": user_sub, "note": note.strip()}
    )
    return current


def note_job_result(job: str, records: Any, now: str) -> None:
    """Trip ``job_failures`` when a watched job has failed three times in a row."""
    if job not in _WATCHED_JOBS:
        return
    runs = records.query_pk(f"JOB#{job}", "RUN#")
    newest = sorted(runs, key=lambda item: str(item.get("sk")))[-3:]
    if len(newest) == 3 and all(item.get("status") == "failed" for item in newest):
        trip("job_failures", f"{job} failed three times", {"job": job}, records, now)


def observed(records: Any) -> dict[str, Any]:
    """Facts the reset table reads from the newest stored rows."""
    return {
        "reconcile_clean": _latest(records, "reconcile") == "succeeded",
        "ingest_complete": _latest(records, "ingest_daily") in {"succeeded", "done"},
        "reasons_read": _reasons_visible(records),
        "exposure_within_level": _exposure_ok(records),
        "job_succeeded": _watched_clear(records),
    }


def _latest(records: Any, job: str) -> str:
    runs = records.query_pk(f"JOB#{job}", "RUN#")
    if not runs:
        return ""
    return str(runs[-1].get("status") or "")


def _reasons_visible(records: Any) -> bool:
    row = _get(records, "order_rejects") or {}
    return bool(row.get("tripped")) and bool(str(row.get("reason") or "").strip())


def _watched_clear(records: Any) -> bool:
    row = _get(records, "job_failures") or {}
    raw_details = row.get("details")
    details = raw_details if isinstance(raw_details, dict) else {}
    job = str(details.get("job") or "")
    names = (job,) if job else tuple(_WATCHED_JOBS)
    return all(_latest(records, name) == "succeeded" for name in names)


def _exposure_ok(records: Any) -> bool:
    snaps = records.query_pk("PORTFOLIO#paper", "SNAP#")
    if not snaps:
        return False
    last = snaps[-1]
    if "gross" not in last and "exposure" not in last:
        return False
    try:
        gross = float(last.get("gross", last.get("exposure")))
        level = float(last.get("level") or 1)
    except (TypeError, ValueError):
        return False
    return gross <= level + 0.10


def _known(name: str) -> None:
    if name not in SCOPES:
        raise BreakerError(name)


def _get(records: Any, name: str) -> dict[str, Any] | None:
    return records.get(f"BREAKER#{name}", "STATE")
