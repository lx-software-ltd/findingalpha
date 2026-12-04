"""The paper gate. This module never reports a live phase."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any, Mapping

_PATH = Path(__file__).resolve().parent / "contracts" / "gate.json"
_DISCLAIMER = "Six months is too short to judge returns. This number does not decide the gate."
_REPORT_END = "This report does not start real-money trading."


def load() -> dict[str, Any]:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def evaluate(date: str, evidence: Mapping[str, object]) -> list[dict[str, Any]]:
    """One row per criterion. Missing evidence is not measurable."""
    rows = []
    for criterion in load()["criteria"]:
        rows.append(_one(criterion, evidence))
    return rows


def phase(results: list[dict[str, Any]], *, paper_started: bool) -> str:
    """``build``, ``paper``, or ``gate_ready``. Real money is a later decision."""
    if not paper_started:
        return "build"
    if results and all(item["status"] == "pass" for item in results):
        return "gate_ready"
    return "paper"


def report(date: str, results: list[dict[str, Any]], performance: str) -> str:
    """The text shown when the gate is reviewed. It cannot start trading."""
    passed = sum(item["status"] == "pass" for item in results)
    lines = [
        f"Gate check {date}",
        f"{passed} of {len(results)} passed.",
        performance,
        _DISCLAIMER,
        _REPORT_END,
    ]
    return "\n".join(lines)


def _one(criterion: dict[str, Any], evidence: Mapping[str, object]) -> dict[str, Any]:
    name = str(criterion["id"])
    current = evidence.get(name)
    if name == "backtestBeatsNetBenchmark":
        return _backtest(criterion, evidence)
    ceiling = criterion.get("max", criterion.get("maxUsd", criterion.get("maxAgeDays")))
    required = criterion.get(
        "min", ceiling if ceiling is not None else criterion.get("equals", criterion.get("through"))
    )
    if current is None:
        return _row(name, "not_measurable", None, required)
    if "min" in criterion or ceiling is not None:
        number = _number(current)
        if number is None:
            return _row(name, "not_measurable", current, required)
        limit = float(criterion["min"]) if "min" in criterion else float(ceiling)
        status = "pass" if (number >= limit if "min" in criterion else number <= limit) else "fail"
    elif "equals" in criterion:
        status = "pass" if current == criterion["equals"] else "fail"
    else:
        status = "pass" if str(current) == str(criterion.get("through")) else "fail"
    return _row(name, status, current, required)


def _backtest(criterion: dict[str, Any], evidence: Mapping[str, object]) -> dict[str, Any]:
    stored = evidence.get("backtestHash")
    current = evidence.get("registerHash")
    beats = evidence.get("backtestBeatsNetBenchmark")
    if not stored or not current or stored != current or beats is None:
        return _row("backtestBeatsNetBenchmark", "not_measurable", beats, True)
    status = "pass" if beats is True else "fail"
    return _row("backtestBeatsNetBenchmark", status, beats, criterion["equals"])


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number


def observed(records: Any, register: Mapping[str, Any], today: date) -> tuple[dict[str, Any], bool]:
    """Evidence the books can support. A missing fact stays off the dict.

    ``registerHash`` is the scoring hash. A saved backtest counts only when
    it was run on that same hash. Notes and reported factors do not change it.
    """
    import methodology

    evidence: dict[str, Any] = {
        "provisionalRegisterEntries": _provisional(register),
        "registerHash": methodology.scoring_hash(dict(register)),
    }
    reference = _reference_backtest(records, register)
    if reference is not None:
        evidence["backtestHash"] = reference.get("registerHash")
        if isinstance(reference.get("beatsNetBenchmark"), bool):
            evidence["backtestBeatsNetBenchmark"] = reference["beatsNetBenchmark"]
    snaps = records.query_pk("PORTFOLIO#paper", "SNAP#")
    opening = [row for row in records.query_pk("PORTFOLIO#paper", "LEDGER#") if row.get("type") == "opening_balance"]
    started = bool(opening)
    invested = [row for row in snaps if _positive(row.get("gross"))]
    first = _first_day(invested, [])
    if first is not None:
        evidence["paperDays"] = (today - first).days
    applied = [row for row in snaps if row.get("rulesApplied") is True]
    if applied:
        evidence["leverageRulesActiveDays"] = len(applied)
    cited = _cited_orders(records)
    if cited is not None:
        evidence["ordersWithThesisAndCitation"] = cited
    cost = _monthly_cost(records)
    if cost is not None:
        evidence["monthlyCostWithinBudget"] = cost
    if _kb_passed(records):
        evidence["kbEvaluationPassed"] = True
    if records.query_pk("SHADOW#paper", "BOOK#"):
        evidence["screenShadowRecorded"] = True
    rate = _success_rate(records, today)
    if rate is not None:
        evidence["jobSuccessRate"] = rate
    mismatches = _mismatches(records, today)
    if mismatches is not None:
        evidence["unexplainedReconcileDifferences"] = mismatches
    drill_age = _drill_age(records, today)
    if drill_age is not None:
        evidence["drillPassed"] = drill_age
    return evidence, started


def _reference_backtest(records: Any, register: Mapping[str, Any]) -> dict[str, Any] | None:
    query = getattr(records, "query_gsi1", None)
    if query is None:
        return None
    size = (register.get("backtest") or {}).get("portfolioSize")
    rows = [
        row
        for row in query("BACKTESTS")
        if isinstance(row, dict) and row.get("status") == "done" and _same_size(row.get("portfolioSize"), size)
    ]
    if not rows:
        return None
    return max(rows, key=lambda row: str(row.get("createdAt") or ""))


def _same_size(saved: object, size: object) -> bool:
    if isinstance(saved, bool) or isinstance(size, bool):
        return False
    try:
        return int(str(saved)) == int(str(size))
    except (TypeError, ValueError):
        return False


def _provisional(register: Mapping[str, Any]) -> int:
    count = 0
    for value in register.values():
        if isinstance(value, dict) and value.get("status") == "provisional":
            count += 1
        elif isinstance(value, list):
            count += sum(isinstance(item, dict) and item.get("status") == "provisional" for item in value)
    return count


def _positive(value: object) -> bool:
    number = _number(value)
    return number is not None and number > 0


def _cited_orders(records: Any) -> float | None:
    """Share of buy orders whose thesis id points at a thesis with a citation."""
    buys = [row for row in records.query_pk("PORTFOLIO#paper", "ORDER#") if row.get("side") == "buy"]
    if not buys:
        return None
    getter = getattr(records, "get", None)
    cited = 0
    for order in buys:
        thesis_id = str(order.get("thesisId") or "")
        digest = str(order.get("registerHash") or "")
        symbol, _sep, version = thesis_id.partition("/")
        if not symbol or not version or thesis_id == "thesis" or digest in {"", "hash"} or getter is None:
            continue
        thesis = getter(f"THESIS#{symbol}", version) or {}
        citations = thesis.get("citations") if isinstance(thesis, dict) else None
        if isinstance(citations, list) and citations:
            cited += 1
    return cited / len(buys)


def _monthly_cost(records: Any) -> float | None:
    """The largest of the last three recorded months. Fewer than three stays unmeasured."""
    amounts: list[tuple[str, float]] = []
    for row in records.query_pk("PORTFOLIO#paper", "LEDGER#"):
        if row.get("type") != "running_cost":
            continue
        number = _number(row.get("amountUsd"))
        if number is None:
            continue
        amounts.append((str(row.get("ts") or row.get("sk") or ""), abs(number)))
    last = sorted(amounts)[-3:]
    if len(last) < 3:
        return None
    return max(amount for _stamp, amount in last)


def _kb_passed(records: Any) -> bool:
    getter = getattr(records, "get", None)
    if getter is None:
        return False
    row = getter("KB#eval", "LATEST") or {}
    if not isinstance(row, dict):
        return False
    hit_at_8 = _number(row.get("hitAt8"))
    hit_at_3 = _number(row.get("hitAt3"))
    return hit_at_8 is not None and hit_at_3 is not None and hit_at_8 >= 16 and hit_at_3 >= 12


def _first_day(snaps: list[dict[str, Any]], opening: list[dict[str, Any]]) -> date | None:
    raw = ""
    if snaps:
        raw = str(snaps[0].get("date") or "")
    elif opening:
        raw = str(opening[0].get("ts") or "")
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _success_rate(records: Any, today: date) -> float | None:
    considered = 0
    succeeded = 0
    for job in ("reconcile", "daily_check", "execute_holds", "ingest_daily"):
        for run in records.query_pk(f"JOB#{job}", "RUN#"):
            if not _in_window(run, today, 180):
                continue
            status = str(run.get("status") or "")
            if status in {"skipped_disabled", "partial"}:
                continue
            considered += 1
            if status == "succeeded":
                succeeded += 1
    if not considered:
        return None
    return succeeded / considered


def _mismatches(records: Any, today: date) -> int | None:
    runs = [run for run in records.query_pk("JOB#reconcile", "RUN#") if _in_window(run, today, 90)]
    if not runs:
        return None
    return sum(str(run.get("errorClass") or "") == "failed_mismatch" for run in runs)


def _drill_age(records: Any, today: date) -> int | None:
    runs = records.query_pk("DRILL#paper", "RUN#")
    if not runs:
        return None
    try:
        stamp = date.fromisoformat(str(runs[-1].get("sk") or "")[4:14])
    except ValueError:
        return None
    return (today - stamp).days


def _in_window(run: dict[str, Any], today: date, days: int) -> bool:
    raw = str(run.get("sk") or "")
    if not raw.startswith("RUN#"):
        return False
    try:
        stamp = date.fromisoformat(raw[4:14])
    except ValueError:
        return False
    return (today - stamp).days <= days


def _row(name: str, status: str, current: Any, required: Any) -> dict[str, Any]:
    return {"id": name, "status": status, "current": current, "required": required, "evidence": name}
