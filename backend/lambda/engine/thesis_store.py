"""Write the thesis version a chair decision implies.

``positionEffect`` is what M09 should do with the row:

- ``open``: a buy of a name we do not hold. M09 may open a position.
- ``keep``: a buy or a hold of a name we already hold. M09 leaves it.
- ``pass``: a hold of a name we do not hold. M09 does not open a position.
- ``exit``: an avoid that cites a source. The ranked book will not buy the
  name, and a holding is sold. ``reason`` is the chair's rationale.
  ``invalid`` is true when the model output failed validation.

An avoid without a citation writes nothing. A cited avoid is stored even
when the name is not held, so the ranked book can refuse it. A buy that the
decline rule turned into an avoid, and an invalid avoid, still write nothing
for a name we do not hold. The new version is written before the previous
active row is superseded, so a crash cannot leave the symbol with no thesis.
"""

from __future__ import annotations

from typing import Any

import timeutil


def apply(case: dict[str, Any], *, now: str | None = None) -> dict[str, Any] | None:
    """Persist one version. Returns the item, or None when no thesis is written."""
    import store

    chair = case.get("chair") or {}
    decision = chair.get("decision")
    symbol = str(case.get("symbol") or "")
    if decision not in {"buy", "hold", "avoid"} or not symbol:
        return None
    held = bool(case.get("held"))
    citations = case.get("citations") or chair.get("citations") or []
    refused = bool(chair.get("buyRefused") or chair.get("invalid"))
    if decision == "avoid" and (not _cited(citations) or (not held and refused)):
        return None
    stamp = now or timeutil.now_iso()
    effect = _effect(str(decision), held)
    status = "exit" if effect == "exit" else "active"
    item: dict[str, Any] = {
        "pk": f"THESIS#{symbol}",
        "sk": f"V#{stamp}",
        "symbol": symbol,
        "status": status,
        "positionEffect": effect,
        "decision": decision,
        "conviction": chair.get("conviction"),
        "thesis": chair.get("thesis") or "",
        "reason": chair.get("rationale") or "",
        "invalid": bool(chair.get("invalid")),
        "killCriteria": chair.get("killCriteria") or [],
        "qualitativeKillCriteria": chair.get("qualitativeKillCriteria") or [],
        "citations": case.get("citations") or chair.get("citations") or [],
        "citationDetail": case.get("citationDetail") or [],
        "objections": (case.get("bear") or {}).get("objections") or [],
        "runId": case.get("runId") or "",
        "registerHash": case.get("registerHash") or "",
        "createdAt": stamp,
    }
    if status == "active":
        item["gsi1pk"] = "THESIS_ACTIVE"
        item["gsi1sk"] = f"{stamp}#{symbol}"
    else:
        item["gsi1pk"] = "THESIS_EXIT"
        item["gsi1sk"] = stamp
    store.put(item)
    _clear_active(symbol, keep=item["sk"])
    return item


def retire_unconfirmed(kept: set[str], held: set[str]) -> list[str]:
    """Supersede active theses for unheld names a finished rebalance did not buy or hold.

    A held name stays. There is no position to exit, so this writes no new version.
    """
    import store

    retired: list[str] = []
    seen: set[str] = set()
    for item in store.query_gsi1("THESIS_ACTIVE"):
        symbol = str(item.get("symbol") or "")
        if not symbol or symbol in kept or symbol in held or symbol in seen:
            continue
        if item.get("gsi1pk") != "THESIS_ACTIVE":
            continue
        _clear_active(symbol, keep="")
        seen.add(symbol)
        retired.append(symbol)
    return retired


def _cited(citations: object) -> bool:
    return isinstance(citations, list) and any(str(item).strip() for item in citations)


def _effect(decision: str, held: bool) -> str:
    if decision == "avoid":
        return "exit"
    if held:
        return "keep"
    return "open" if decision == "buy" else "pass"


def _clear_active(symbol: str, *, keep: str) -> None:
    import store

    for item in store.query_pk(f"THESIS#{symbol}"):
        if item.get("sk") == keep or item.get("gsi1pk") != "THESIS_ACTIVE":
            continue
        store.update(
            str(item["pk"]),
            str(item["sk"]),
            "REMOVE gsi1pk, gsi1sk SET #status = :superseded",
            {":superseded": "superseded"},
            {"#status": "status"},
        )
