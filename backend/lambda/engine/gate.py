"""The paper gate. This module never reports a live phase."""

from __future__ import annotations

import json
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
    if "min" in criterion:
        status = "pass" if _float(current) >= float(criterion["min"]) else "fail"
    elif ceiling is not None:
        status = "pass" if _float(current) <= float(ceiling) else "fail"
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


def _float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return 0.0
    return float(value)


def _row(name: str, status: str, current: Any, required: Any) -> dict[str, Any]:
    return {"id": name, "status": status, "current": current, "required": required, "evidence": name}
