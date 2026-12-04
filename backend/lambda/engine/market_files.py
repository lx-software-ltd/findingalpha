"""Read stored prices and splits once, then look up a symbol."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import s3io


def sessions(bucket: str, client: Any = None) -> list[str]:
    """Every stored session date."""
    found: list[str] = []
    for key in s3io.list_keys(bucket, "reference/calendar/", client=client):
        payload = s3io.get_json(bucket, key, client=client)
        if isinstance(payload, dict):
            found.extend(str(day) for day in payload.get("sessions") or [])
    return sorted(set(found))


# momentum_12_1 and volatility_252 both read 253 closes ending on the screen date.
FACTOR_CLOSES = 253


def closes_for_screen(
    bucket: str, day: str, sessions_on: list[str], client: Any = None
) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    """The sessions the trend factors read, and each symbol's close on those dates.

    One session before the 253-session window is kept so a gap at the start
    still carries the previous close. Older bars are not retained.
    """
    prior = [item for item in sessions_on if item <= day]
    used = prior[-(FACTOR_CLOSES + 1) :] if len(prior) > FACTOR_CLOSES else prior
    wanted = set(used)
    grouped: dict[str, dict[str, float]] = {}
    for key in s3io.list_keys(bucket, "prices/adj/", client=client):
        if not key.endswith("bars.jsonl.gz"):
            continue
        for row in s3io.get_jsonl_gz(bucket, key, client=client):
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or "")
            stamp = str(row.get("date") or "")[:10]
            close = _number(row.get("close"))
            if not symbol or stamp not in wanted or close is None:
                continue
            grouped.setdefault(symbol, {})[stamp] = close
    bars = {
        symbol: [{"date": stamp, "close": close} for stamp, close in sorted(days.items())]
        for symbol, days in grouped.items()
    }
    return used, bars


def priced_session(bucket: str, sessions_on: list[str], today: str, client: Any = None) -> tuple[str, str]:
    """The newest stored raw file, and the session that should already be stored.

    ``today`` is a New York date. A later calendar date is ignored, so a
    calendar that runs to 31 December is not treated as a price file. The
    session dated today is used when its file is already stored. That file
    is written at 12:00 Hong Kong, which is still the previous evening in
    New York during winter. The first value is empty when no file exists.
    It is older than the second when a session in between has no file yet.
    """
    prior = [day for day in sessions_on if day <= today]
    if not prior:
        return "", ""
    expected = prior[-1]
    for day in reversed(prior):
        if s3io.exists(bucket, f"prices/raw/date={day}/bars.jsonl.gz", client=client):
            return day, expected
    return "", expected


def raw_closes(bucket: str, day: str, sessions_on: list[str], client: Any = None) -> dict[str, float]:
    """Close on the last session on or before ``day``. One raw file."""
    prior = [item for item in sessions_on if item <= day]
    if not prior:
        return {}
    key = f"prices/raw/date={prior[-1]}/bars.jsonl.gz"
    if not s3io.exists(bucket, key, client=client):
        return {}
    closes: dict[str, float] = {}
    for row in s3io.get_jsonl_gz(bucket, key, client=client):
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        close = _number(row.get("close"))
        if close is not None:
            closes[str(row["symbol"])] = close
    return closes


# A year, plus the 450-day share-count age, plus a month. The count used
# a year ago can itself be 450 days old, and a split in between still applies.
SPLIT_LOOKBACK_DAYS = 365 + 450 + 30


def splits_until(
    bucket: str, day: str, client: Any = None, *, lookback_days: int = SPLIT_LOOKBACK_DAYS
) -> dict[str, list[tuple[str, float]]]:
    """Split ratios with an ex-date in the ``lookback_days`` before ``day``."""
    start = (date.fromisoformat(day) - timedelta(days=lookback_days)).isoformat()
    found: dict[str, list[tuple[str, float]]] = {}
    for key in s3io.list_keys(bucket, "corporate-actions/date=", client=client):
        stamp = key.split("date=", 1)[1][:10]
        if stamp < start or stamp > day:
            continue
        for row in s3io.get_jsonl_gz(bucket, key, client=client):
            parsed = split_ratio(row) if isinstance(row, dict) else None
            if parsed is None:
                continue
            symbol, ex, ratio = parsed
            found.setdefault(symbol, []).append((ex, ratio))
    return found


def split_ratio(row: dict[str, Any]) -> tuple[str, str, float] | None:
    """``(symbol, ex-date, splitTo / splitFrom)`` when the row is a split."""
    symbol = str(row.get("symbol") or "")
    ex = str(row.get("exDate") or "")[:10]
    old = _number(row.get("splitFrom"))
    new = _number(row.get("splitTo"))
    if not symbol or len(ex) != 10 or old is None or new is None or old <= 0 or new <= 0:
        return None
    return symbol, ex, new / old


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)
