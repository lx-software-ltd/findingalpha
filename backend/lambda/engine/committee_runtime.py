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


def live_chat(messages: list[dict[str, str]], role: str, model: str) -> tuple[str, dict[str, Any]]:
    import openrouter_client

    completion = openrouter_client.chat_completion(
        messages,
        model,
        None,
        60,
        json_mode=True,
        temperature=float(committee_contract.load()["temperature"]),
        max_tokens=llm_budget.max_output_tokens(role),
        deny_data_collection=True,
        wall_clock_seconds=90,
    )
    return completion.text, completion.usage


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
