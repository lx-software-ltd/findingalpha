"""Inputs for the scheduled paper cycle. A closed book is skipped, not failed."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

_NEW_YORK = ZoneInfo("America/New_York")


def reconcile_call(
    *,
    records: Any = None,
    broker: Any = None,
    register: dict[str, Any] | None = None,
    prices: dict[str, Any] | None = None,
    today: date | None = None,
    dividends: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Arguments for ``reconcile.run``, or a skip/failure result."""
    records = _records(records)
    if not _opened(records):
        return {"ok": True, "status": "skipped_no_book"}
    day = today or _today()
    loaded = _register(register)
    dates = _dates(records, day)
    if prices is None:
        prices = _prices(set(_positions(records)))
        if prices is None:
            return {"ok": False, "status": "failed", "error": "prices missing"}
    return {
        "broker": broker if broker is not None else _broker(),
        "records": records,
        "register": loaded,
        "prices": prices,
        "dates": dates,
        "dividends": dividends if dividends is not None else _dividends(dates),
    }


def daily_call(
    *,
    records: Any = None,
    register: dict[str, Any] | None = None,
    prices: dict[str, Any] | None = None,
    today: date | None = None,
    theses: list[dict[str, Any]] | None = None,
    market: dict[str, float] | None = None,
    leverage_enabled: bool | None = None,
    committee_enabled: bool | None = None,
) -> dict[str, Any]:
    """Arguments for ``daily_check.run``, plus the session date."""
    import breakers
    import ledger

    records = _records(records)
    if not _opened(records):
        return {"ok": True, "status": "skipped_no_book"}
    day = today or _today()
    if prices is None:
        prices = _prices(set(_positions(records)))
        if prices is None:
            return {"ok": False, "status": "failed", "error": "prices missing"}
    priced = {symbol: Decimal(str(value)) for symbol, value in prices.items()}
    switches = _switches(leverage_enabled, committee_enabled)
    return {
        "date": day.isoformat(),
        "today": day,
        "records": records,
        "register": _register(register),
        "theses": theses if theses is not None else _theses(),
        "snapshots": {},
        "positions": ledger.positions(records),
        "prices": priced,
        "equity": ledger.equity(priced, records),
        "costs": {},
        "filings": {},
        "news": {},
        "universe": set(priced),
        "market": market,
        "equity_series": _series(records),
        "current_level": _level(records),
        "leverage_enabled": switches[0],
        "committee_enabled": switches[1],
        "reconcile_clean": breakers.observed(records)["reconcile_clean"],
    }


def execution_call(
    *,
    records: Any = None,
    broker: Any = None,
    register: dict[str, Any] | None = None,
    prices: dict[str, float] | None = None,
    now: str | None = None,
    today: date | None = None,
    newest_price_date: str | None = None,
    previous_session: str | None = None,
) -> dict[str, Any]:
    """Arguments for ``execution.execute_holds``."""
    records = _records(records)
    day = today or _today()
    newest, previous = _price_dates(day)
    return {
        "broker": broker if broker is not None else _broker(),
        "records": records,
        "register": _register(register),
        "prices": prices if prices is not None else _held_prices(records),
        "now": now or _now(),
        "today": day,
        "newest_price_date": newest if newest_price_date is None else newest_price_date,
        "previous_session": previous if previous_session is None else previous_session,
        "trading_enabled": True,
    }


def continue_call(**kwargs: Any) -> dict[str, Any]:
    """The subset of the execution arguments that releases buys."""
    spec = execution_call(**kwargs)
    if "broker" not in spec:
        return spec
    kept = ("broker", "records", "register", "prices", "now", "trading_enabled")
    return {key: spec[key] for key in kept}


def post_trade_call(*, records: Any = None, broker: Any = None, now: str | None = None) -> dict[str, Any]:
    return {
        "broker": broker if broker is not None else _broker(),
        "records": _records(records),
        "now": now or _now(),
    }


def _records(records: Any) -> Any:
    if records is not None:
        return records
    import store

    return store


def _opened(records: Any) -> bool:
    import ledger

    return bool(ledger._of_type(records, "opening_balance"))


def _positions(records: Any) -> dict[str, Any]:
    import ledger

    return ledger.positions(records)


def _register(register: dict[str, Any] | None) -> dict[str, Any]:
    if register is not None:
        return register
    import methodology

    return methodology.load()


def _today() -> date:
    import timeutil

    return timeutil.utc_now().astimezone(_NEW_YORK).date()


def _now() -> str:
    import timeutil

    return timeutil.now_iso()


def _dates(records: Any, today: date) -> list[str]:
    import ledger

    snaps = records.query_pk(ledger.PK, "SNAP#")
    if not snaps:
        return [today.isoformat()]
    try:
        start = date.fromisoformat(str(snaps[-1].get("date") or "")[:10]) + timedelta(days=1)
    except ValueError:
        return [today.isoformat()]
    if start > today:
        return [today.isoformat()]
    days: list[str] = []
    cursor = start
    while cursor <= today:
        days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days


def _series(records: Any) -> list[float]:
    import ledger

    values = []
    for snap in records.query_pk(ledger.PK, "SNAP#"):
        try:
            values.append(float(snap.get("equity") or 0))
        except (TypeError, ValueError):
            continue
    return values or [0.0]


def _level(records: Any) -> float:
    import ledger

    snaps = records.query_pk(ledger.PK, "SNAP#")
    if not snaps:
        return 1.0
    try:
        return float(snaps[-1].get("level") or 1)
    except (TypeError, ValueError):
        return 1.0


def _theses() -> list[dict[str, Any]]:
    import store

    return [dict(row) for row in store.query_gsi1("THESIS_ACTIVE")]


def _switches(leverage: bool | None, committee: bool | None) -> tuple[bool, bool]:
    if leverage is not None and committee is not None:
        return leverage, committee
    import kill_switch

    return (
        kill_switch.is_enabled("leverageEnabled") if leverage is None else leverage,
        kill_switch.is_enabled("committeeEnabled") if committee is None else committee,
    )


def _broker() -> Any:
    import broker_alpaca
    import http_client
    import kill_switch

    return broker_alpaca.from_secret(
        get_json=http_client.get_json,
        post_json=http_client.post_json,
        patch_json=http_client.patch_json,
        leverage_enabled=kill_switch.is_enabled("leverageEnabled"),
    )


def _prices(symbols: set[str]) -> dict[str, str] | None:
    closes, _newest, _previous = _closes()
    if closes is None:
        return None
    if any(symbol not in closes for symbol in symbols):
        return None
    return {symbol: str(closes[symbol]) for symbol in symbols}


def _held_prices(records: Any) -> dict[str, float]:
    symbols = set(_positions(records))
    for order in records.query_pk("PORTFOLIO#paper", "ORDER#"):
        if order.get("status") == "held" and order.get("symbol"):
            symbols.add(str(order["symbol"]))
    closes, _newest, _previous = _closes()
    if not closes:
        return {}
    return {symbol: float(closes[symbol]) for symbol in symbols if symbol in closes}


def _price_dates(today: date) -> tuple[str, str]:
    _loaded, newest, previous = _closes()
    if not newest:
        return "", today.isoformat()
    return newest, previous or newest


def _closes() -> tuple[dict[str, float] | None, str, str]:
    try:
        import config
        import market_files

        bucket = config.data_bucket_name()
        sessions = market_files.sessions(bucket)
        if not sessions:
            return None, "", ""
        newest = sessions[-1]
        previous = sessions[-2] if len(sessions) > 1 else newest
        return market_files.raw_closes(bucket, newest, sessions), newest, previous
    except Exception:
        return None, "", ""


def _dividends(dates: list[str]) -> list[dict[str, Any]]:
    try:
        import config
        import s3io

        bucket = config.data_bucket_name()
    except Exception:
        return []
    found: list[dict[str, Any]] = []
    for day in dates:
        found.extend(_dividend_file(s3io, bucket, day))
    return found


def _dividend_file(s3io: Any, bucket: str, day: str) -> list[dict[str, Any]]:
    """Dividends from one date file. A missing or unreadable file yields nothing new."""
    key = f"corporate-actions/date={day}/actions.jsonl.gz"
    rows: list[dict[str, Any]] = []
    try:
        if not s3io.exists(bucket, key):
            return rows
        for row in s3io.get_jsonl_gz(bucket, key):
            if not isinstance(row, dict) or row.get("type") != "cash_dividend":
                continue
            if row.get("cashPerShare") is None or not row.get("symbol"):
                continue
            rows.append(
                {
                    "symbol": str(row["symbol"]),
                    "exDate": str(row.get("exDate") or day)[:10],
                    "cashPerShare": row["cashPerShare"],
                }
            )
    except Exception:
        return rows
    return rows
