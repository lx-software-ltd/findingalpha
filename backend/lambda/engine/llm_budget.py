"""Daily and monthly caps for committee model calls.

The rows are ``USAGE#<utc-date>`` / ``LLM`` and ``USAGE#<yyyy-mm>`` / ``LLM``.
``record`` adds to both. ``check`` refuses when either cap is already reached.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import timeutil


class BudgetExceeded(Exception):
    """The day cap or the month cap is already reached."""


def _budgets() -> dict[str, Any]:
    bundled = Path(__file__).resolve().parent / "contracts" / "budgets.json"
    path = bundled if bundled.exists() else Path(__file__).resolve().parents[3] / "contracts" / "budgets.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    llm = payload.get("llm")
    if not isinstance(llm, dict):
        raise BudgetExceeded("model budget is not configured")
    return llm


def _money(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or value is None:
        return Decimal("0")
    return Decimal(str(value))


def cap_today(is_rebalance_day: bool) -> Decimal:
    """The day cap. The rebalance cap applies only when the caller says so."""
    limits = _budgets()
    key = "rebalanceDayUsd" if is_rebalance_day else "dailyUsd"
    return _money(limits[key])


def month_cap() -> Decimal:
    return _money(_budgets()["monthlyUsd"])


def max_output_tokens(role: str) -> int:
    tokens = _budgets().get("maxOutputTokens") or {}
    value = tokens.get(role)
    if isinstance(value, bool) or not isinstance(value, int):
        raise BudgetExceeded(f"no output cap for {role}")
    return value


def _day_key(moment: Any) -> str:
    return moment.strftime("%Y-%m-%d")


def _month_key(moment: Any) -> str:
    return moment.strftime("%Y-%m")


def _spent(item: dict[str, Any] | None) -> Decimal:
    if not item:
        return Decimal("0")
    return _money(item.get("cost"))


def spent(*, now: Any = None) -> tuple[Decimal, Decimal]:
    """Cost so far today and this month."""
    import store

    moment = now or timeutil.utc_now()
    day = store.get(f"USAGE#{_day_key(moment)}", "LLM")
    month = store.get(f"USAGE#{_month_key(moment)}", "LLM")
    return _spent(day), _spent(month)


def check(is_rebalance_day: bool = False, *, now: Any = None) -> None:
    """Raise when today's cost or this month's cost is already at the cap."""
    day, month = spent(now=now)
    if day >= cap_today(is_rebalance_day) or month >= month_cap():
        raise BudgetExceeded("model budget exhausted")


def record(usage: dict[str, Any], role: str, model: str, *, now: Any = None) -> None:
    """Add one call's cost and tokens to the day row and the month row."""
    import store

    moment = now or timeutil.utc_now()
    values = {
        ":cost": _money((usage or {}).get("cost")),
        ":prompt": int((usage or {}).get("promptTokens") or 0),
        ":completion": int((usage or {}).get("completionTokens") or 0),
        ":one": 1,
        ":role": role,
        ":model": model,
        ":now": timeutil.format_iso_millis(moment),
    }
    expression = (
        "ADD cost :cost, promptTokens :prompt, completionTokens :completion, calls :one "
        "SET model = :model, #role = :role, updatedAt = :now"
    )
    for key in (_day_key(moment), _month_key(moment)):
        store.update(f"USAGE#{key}", "LLM", expression, values, {"#role": "role"})
