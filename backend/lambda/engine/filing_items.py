"""Item codes on an 8-K. Address, phone, and tax fields are never stored."""

from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

_RESULTS = "2.02"
_EIGHT_K = frozenset({"8-K", "8-K/A"})
Submissions = Callable[[str], dict[str, Any]]


def attach(
    rows: list[dict[str, Any]],
    fetch: Submissions | None,
    cache: dict[str, dict[str, list[str]] | None] | None = None,
    context: Any = None,
) -> list[dict[str, Any]]:
    """Add ``items`` to each 8-K. A failed lookup leaves the row without them.

    ``fetch`` of None does no lookup. One submissions document is read per
    CIK, and ``cache`` keeps that document across days. A 10-K or 10-Q is
    not looked up. A context with under 20 seconds left skips new lookups.
    """
    if fetch is None:
        return rows
    store = cache if cache is not None else {}
    for row in rows:
        if str(row.get("form") or "") not in _EIGHT_K:
            continue
        cik = str(row.get("cik") or "")
        if cik not in store:
            if not _budget(context):
                continue
            store[cik] = _load(fetch, cik)
        found = store[cik]
        if not found:
            continue
        items = found.get(_accession(str(row.get("path") or "")))
        if items:
            row["items"] = items
    return rows


def results_release(row: dict[str, Any]) -> bool:
    """True when the row is an 8-K that reports item 2.02."""
    items = row.get("items")
    return str(row.get("form") or "") in _EIGHT_K and isinstance(items, list) and _RESULTS in items


def _load(fetch: Submissions, cik: str) -> dict[str, list[str]] | None:
    try:
        payload = fetch(cik)
    except Exception as exc:
        logger.info("filing items unavailable error=%s", type(exc).__name__)
        return None
    return _index(payload)


def _index(payload: Any) -> dict[str, list[str]]:
    if not isinstance(payload, dict):
        return {}
    recent = payload.get("filings")
    recent = recent.get("recent") if isinstance(recent, dict) else None
    if not isinstance(recent, dict):
        return {}
    numbers = recent.get("accessionNumber")
    raw_items = recent.get("items")
    if not isinstance(numbers, list) or not isinstance(raw_items, list):
        return {}
    found: dict[str, list[str]] = {}
    for number, raw in zip(numbers, raw_items, strict=False):
        parts = [part.strip() for part in str(raw or "").split(",") if part.strip()]
        if parts:
            found[str(number)] = parts
    return found


def _accession(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0]


def _budget(context: Any) -> bool:
    remaining = getattr(context, "get_remaining_time_in_millis", None)
    if remaining is None:
        return True
    try:
        return int(remaining()) >= 20_000
    except (TypeError, ValueError):
        return True
