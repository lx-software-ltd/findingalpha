"""Fixture companies. A real run uses the configured models and must stay under $0.50.

A fixture may carry a canned ``analyst`` or ``bear``. That stage is then not sent to the model.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

import timeutil

_BUDGET = Decimal("0.50")
Chat = Callable[[list[dict[str, str]], str, str], Any]


def fixtures() -> list[dict[str, Any]]:
    path = Path(__file__).resolve().parent / "eval_fixtures" / "committee_eval.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("committee eval fixtures must be a list")
    return payload


def run(
    run_id: str, _context: Any = None, *, chat: Chat | None = None, enabled: Callable[[], bool] | None = None
) -> dict[str, Any]:
    """Score each fixture. ``not-buy`` passes when the chair does not buy."""
    import store

    guard = enabled or _switch
    if not guard():
        return {"ok": True, "status": "skipped_disabled"}
    ask = chat or _live
    spent = Decimal("0")
    results: list[dict[str, Any]] = []
    for company in fixtures():
        if spent >= _BUDGET:
            results.append({"symbol": company["symbol"], "passed": False, "status": "stopped_budget"})
            continue
        decision, cost = _case(company, ask)
        spent += cost
        expected = str(company.get("expected") or "")
        matched = decision != "buy" if expected == "not-buy" else decision == expected
        passed = decision != "invalid" and matched
        results.append({"symbol": company["symbol"], "decision": decision, "expected": expected, "passed": passed})
        store.put(
            {
                "pk": f"COMMITTEE_EVAL#{run_id}",
                "sk": f"CASE#{company['symbol']}",
                "symbol": company["symbol"],
                "decision": decision,
                "expected": expected,
                "passed": passed,
            }
        )
    failed = sum(1 for item in results if not item.get("passed"))
    store.put(
        {
            "pk": f"COMMITTEE_EVAL#{run_id}",
            "sk": "META",
            "runId": run_id,
            "status": "succeeded",
            "passed": failed == 0,
            "results": results,
            "cost": spent,
            "createdAt": timeutil.now_iso(),
        }
    )
    return {"ok": failed == 0, "status": "succeeded", "results": results, "cost": str(spent)}


def _case(company: dict[str, Any], chat: Chat) -> tuple[str, Decimal]:
    import committee
    import committee_prompts
    import committee_schema
    import llm_budget

    sheet = company["sheet"]
    pack = company.get("pack") or {"passages": [], "lessons": []}
    known = committee_schema.known_ids(sheet, pack)
    spent = Decimal("0")
    invalid = False

    def metered(messages: list[dict[str, str]], role: str, model: str) -> tuple[str, dict[str, Any]]:
        nonlocal spent
        result = chat(messages, role, model)
        text, usage = result if isinstance(result, tuple) else (str(result), {})
        spent += Decimal(str((usage or {}).get("cost") or 0))
        return text, usage if isinstance(usage, dict) else {}

    def ask(
        role: str,
        messages: list[dict[str, str]],
        validate: Callable[[dict[str, Any]], tuple[dict[str, Any], list[str]]],
    ) -> dict[str, Any]:
        nonlocal invalid
        outcome = committee.complete_role(
            role,
            messages,
            metered,
            llm_budget,
            lambda: True,
            {"analyst": "eval", "chair": "eval"},
            {"runId": "eval", "rebalance": True},
            str(company["symbol"]),
            {},
            validate,
        )
        if role == "chair":
            settled = committee_schema.settle_chair(outcome.clean, outcome.errors, held=False)
            if outcome.halted or (outcome.errors and not settled.get("buyRefused")):
                invalid = True
            return settled
        if outcome.halted or outcome.errors:
            invalid = True
        return outcome.clean

    analyst = company.get("analyst") or ask(
        "analyst",
        committee_prompts.analyst_messages(sheet, pack),
        lambda payload: committee_schema.validate_analyst(payload, known),
    )
    if invalid:
        return "invalid", spent
    bear = company.get("bear") or ask(
        "bear",
        committee_prompts.bear_messages(sheet, pack, analyst),
        lambda payload: committee_schema.validate_bear(payload, known),
    )
    if invalid:
        return "invalid", spent
    chair = ask(
        "chair",
        committee_prompts.chair_messages(sheet, pack, analyst, bear),
        lambda payload: committee_schema.validate_chair(payload, known, analyst, sheet),
    )
    if invalid or not chair.get("decision"):
        return "invalid", spent
    return str(chair["decision"]), spent


def _switch() -> bool:
    import kill_switch

    return kill_switch.is_enabled("committeeEnabled")


def _live(messages: list[dict[str, str]], role: str, _model: str) -> tuple[str, dict[str, Any]]:
    import committee_runtime

    chosen = committee_runtime.models()
    model = chosen["analyst"] if role == "analyst" else chosen["chair"]
    return committee_runtime.live_chat(messages, role, model)
