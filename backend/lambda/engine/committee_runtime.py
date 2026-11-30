"""Inputs and the live model call for a committee run."""

from __future__ import annotations

import os
from typing import Any

import committee_contract
import llm_budget


def shortlist() -> list[str]:
    import config
    import s3io
    import store

    rows = store.query_gsi1_latest("SCREENS", 1)
    if not rows:
        return []
    day = str(rows[0].get("asOf") or "")
    limit = int(rows[0].get("shortlistSize") or committee_contract.load()["stages"]["analystInputSize"])
    key = f"screens/date={day}/scores.jsonl.gz"
    if not day or not s3io.exists(config.data_bucket_name(), key):
        return []
    found = []
    for row in s3io.get_jsonl_gz(config.data_bucket_name(), key):
        rank = row.get("rank")
        if isinstance(rank, int) and not isinstance(rank, bool) and rank <= limit and row.get("symbol"):
            found.append((rank, str(row["symbol"])))
    found.sort()
    return [symbol for _rank, symbol in found]


def held() -> list[str]:
    import store

    found = []
    for item in store.query_pk("POSITION#paper"):
        symbol = item.get("symbol")
        qty = item.get("qty") or item.get("quantity") or 0
        if symbol and qty:
            found.append(str(symbol))
    return found


def register_hash(sheet_for: Any, symbols: list[str]) -> str:
    if sheet_for and symbols:
        return str(sheet_for(symbols[0]).get("registerHash") or "")
    try:
        import methodology

        return methodology.register_hash(methodology.load())
    except Exception:
        return ""


def models() -> dict[str, str]:
    return {
        "analyst": os.environ.get("COMMITTEE_ANALYST_MODEL", ""),
        "chair": os.environ.get("COMMITTEE_CHAIR_MODEL", ""),
    }


def switch_on() -> bool:
    import kill_switch

    return kill_switch.is_enabled("committeeEnabled")


CALL_TIMEOUT_SECONDS = 150
CALL_NEED_MS = 180_000


def live_chat(messages: list[dict[str, str]], role: str, model: str) -> tuple[str, dict[str, Any]]:
    import openrouter_client

    completion = openrouter_client.chat_completion(
        messages,
        model,
        None,
        CALL_TIMEOUT_SECONDS,
        json_mode=True,
        temperature=float(committee_contract.load()["temperature"]),
        max_tokens=llm_budget.max_output_tokens(role),
        deny_data_collection=True,
        wall_clock_seconds=CALL_TIMEOUT_SECONDS,
    )
    return completion.text, {**completion.usage, "finishReason": completion.finish_reason}


def archive_payload(messages: list[dict[str, str]], text: str, usage: Any = None) -> dict[str, Any]:
    extra = usage if isinstance(usage, dict) else {}
    return {
        "messages": messages,
        "response": text,
        "finishReason": str(extra.get("finishReason") or ""),
        "usage": {
            "promptTokens": int(extra.get("promptTokens") or 0),
            "completionTokens": int(extra.get("completionTokens") or 0),
            "cost": extra.get("cost") or 0,
        },
    }


class RoleOutcome:
    """One role. ``halted`` is a budget, switch, or time stop, which is not an invalid reply."""

    def __init__(self, text: str | None, clean: dict[str, Any], errors: list[str], halted: bool) -> None:
        self.text = text
        self.clean = clean
        self.errors = errors
        self.halted = halted


class SteadyClock:
    def get_remaining_time_in_millis(self) -> int:
        return 900_000


steady_clock = SteadyClock()


def millis(clock: Any) -> int:
    fn = getattr(clock, "get_remaining_time_in_millis", None)
    if not callable(fn):
        return 900_000
    try:
        return int(fn())
    except (TypeError, ValueError):
        return 900_000


def case_shell(meta: dict[str, Any], symbol: str, current: dict[str, Any] | None) -> dict[str, Any]:
    case = dict(current or {})
    case["pk"] = f"COMMITTEE#{meta['runId']}"
    case["sk"] = f"CASE#{symbol}"
    case["symbol"] = symbol
    return case


def seal(job: str) -> None:
    """A budget stop must not be resumed by the next tick."""
    import store

    row = store.get(f"JOB#{job}", "STATE")
    if not isinstance(row, dict):
        return
    row["status"] = "done"
    row.pop("leaseUntil", None)
    store.put(row)


def order_key(value: Any) -> float:
    """A sort key. ``unknown`` and NaN sort as zero."""
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    if number != number:
        return 0.0
    return number


def composite_of(sheet: dict[str, Any]) -> float:
    """The composite fact as a finite float. ``unknown`` sorts as zero."""
    for fact in sheet.get("facts") or []:
        if not isinstance(fact, dict) or fact.get("label") != "Composite":
            continue
        text = str(fact.get("value") or "").strip()
        if not text or text.lower() == "unknown":
            return 0.0
        try:
            number = float(text)
        except ValueError:
            return 0.0
        if number != number:
            return 0.0
        return number
    return 0.0


class Clock:
    def get_remaining_time_in_millis(self) -> int:
        return 900_000


class HaltClock:
    def __init__(self, inner: Any, halted: dict[str, str]) -> None:
        self._inner = inner
        self._halted = halted

    def get_remaining_time_in_millis(self) -> int:
        if self._halted:
            return 0
        return int(self._inner.get_remaining_time_in_millis())
