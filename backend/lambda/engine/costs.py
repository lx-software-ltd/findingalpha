"""Model spend, knowledge-base cost, and the fixed AWS estimate against the ceiling."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import llm_budget


def summary() -> dict[str, Any]:
    day, month = llm_budget.spent()
    limits = _limits()
    kb = _knowledge()
    aws = _money(limits["awsMonthlyUsd"])
    storage = _money((kb.get("cost") or {}).get("storageUsd"))
    retrieval = _money((kb.get("cost") or {}).get("retrievalUsd"))
    total = month + storage + retrieval + aws
    ceiling = _money(limits["ceilingUsd"])
    return {
        "dayUsd": _float(day),
        "dayCapUsd": _float(llm_budget.cap_today(False)),
        "rebalanceDayCapUsd": _float(llm_budget.cap_today(True)),
        "monthUsd": _float(month),
        "monthCapUsd": _float(llm_budget.month_cap()),
        "knowledgeBase": {
            "bytes": int(kb.get("bytes") or 0),
            "retrievals": int(kb.get("retrievals") or 0),
            "storageUsd": _float(storage),
            "retrievalUsd": _float(retrieval),
        },
        "awsMonthlyUsd": _float(aws),
        "totalUsd": _float(total),
        "ceilingUsd": _float(ceiling),
    }


def _knowledge() -> dict[str, Any]:
    try:
        import kb_status

        payload = kb_status.status_payload()
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _limits() -> dict[str, Any]:
    bundled = Path(__file__).resolve().parent / "contracts" / "budgets.json"
    path = bundled if bundled.exists() else Path(__file__).resolve().parents[3] / "contracts" / "budgets.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    fixed = payload.get("fixed")
    if not isinstance(fixed, dict):
        raise llm_budget.BudgetExceeded("fixed cost is not configured")
    return fixed


def _money(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or value is None:
        return Decimal("0")
    return Decimal(str(value))


def _float(value: Decimal) -> float:
    return float(round(value, 2))
