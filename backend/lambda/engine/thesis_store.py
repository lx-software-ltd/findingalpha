"""Write the thesis version a chair decision implies. Avoid on a name we do not hold writes nothing."""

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
    if decision == "avoid" and not held:
        return None
    stamp = now or timeutil.now_iso()
    _clear_active(symbol)
    status = "exit" if decision == "avoid" else "active"
    item: dict[str, Any] = {
        "pk": f"THESIS#{symbol}",
        "sk": f"V#{stamp}",
        "symbol": symbol,
        "status": status,
        "decision": decision,
        "conviction": chair.get("conviction"),
        "thesis": chair.get("thesis") or "",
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
    store.put(item)
    return item


def _clear_active(symbol: str) -> None:
    import store

    for item in store.query_pk(f"THESIS#{symbol}"):
        if item.get("gsi1pk") != "THESIS_ACTIVE":
            continue
        store.update(
            str(item["pk"]),
            str(item["sk"]),
            "REMOVE gsi1pk, gsi1sk SET #status = :superseded",
            {":superseded": "superseded"},
            {"#status": "status"},
        )
