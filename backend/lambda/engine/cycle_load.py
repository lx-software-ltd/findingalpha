"""Inputs for the scheduled paper cycle. A closed book is skipped, not failed."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)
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
        "level": _stored_level(records)[0],
        "rules_applied": _stored_level(records)[1],
        "settlement_debits": _borrowed(records, dates),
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
    held = set(ledger.positions(records))
    facts = _daily_facts(records, held, day.isoformat(), leverage_enabled=switches[0])
    return {
        "date": day.isoformat(),
        "today": day,
        "records": records,
        "register": _register(register),
        "theses": theses if theses is not None else _theses(),
        "snapshots": facts["snapshots"],
        "positions": ledger.positions(records),
        "prices": priced,
        "equity": ledger.equity(priced, records),
        "costs": facts["costs"],
        "filings": facts["filings"],
        "news": facts["news"],
        "universe": set(priced),
        "market": market if market is not None else facts["market"],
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
    """Active theses, plus the newest exit for a symbol that has no active row.

    A cited avoid is an exit. The ranked book has to see it or it buys the name.
    """
    import store

    active = [dict(row) for row in store.query_gsi1("THESIS_ACTIVE") if isinstance(row, dict)]
    covered = {str(row.get("symbol") or "") for row in active}
    latest: dict[str, dict[str, Any]] = {}
    for row in store.query_gsi1("THESIS_EXIT"):
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in covered:
            continue
        current = latest.get(symbol)
        if current is None or str(row.get("sk") or "") > str(current.get("sk") or ""):
            latest[symbol] = dict(row)
    return active + list(latest.values())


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
        newest, expected = market_files.priced_session(bucket, sessions, _today().isoformat())
        if not newest:
            return None, "", expected
        return market_files.raw_closes(bucket, newest, sessions), newest, expected
    except Exception:
        return None, "", ""


def remember_level(records: Any, level: float, rules_applied: bool) -> None:
    """Keep the leverage decision for the next reconcile and the newest snapshot."""
    import ledger

    records.put({"pk": ledger.PK, "sk": "LEVEL", "level": float(level), "rulesApplied": bool(rules_applied)})
    snaps = records.query_pk(ledger.PK, "SNAP#")
    if not snaps:
        return
    last = snaps[-1]
    last["level"] = float(level)
    last["rulesApplied"] = bool(rules_applied)
    records.put(last)


def _stored_level(records: Any) -> tuple[float, bool]:
    import ledger

    row = records.get(ledger.PK, "LEVEL") or {}
    try:
        level = float(row.get("level") or 1)
    except (TypeError, ValueError):
        level = 1.0
    return level, bool(row.get("rulesApplied"))


def _borrowed(records: Any, dates: list[str]) -> dict[str, float]:
    """The cash debit at the end of each date. A later fill is not charged backward."""
    import ledger

    entries = [entry for entry in records.query_pk(ledger.PK, "LEDGER#") if not entry.get("synthetic")]
    found: dict[str, float] = {}
    for day in dates:
        total = Decimal("0")
        for entry in entries:
            if str(entry.get("ts") or "")[:10] <= day:
                total += _money(entry.get("amountUsd"))
        found[day] = float(max(Decimal("0"), -total))
    return found


def _money(value: object) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")


def _daily_facts(records: Any, symbols: set[str], day: str, *, leverage_enabled: bool = False) -> dict[str, Any]:
    """Each fact stands alone. The full price history is loaded only while leverage is on."""
    import cycle_data

    facts: dict[str, Any] = {"snapshots": {}, "costs": {}, "filings": {}, "news": {}, "market": None}
    _one_fact(facts, "snapshots", lambda: cycle_data.factor_snapshots(symbols))
    _one_fact(facts, "filings", lambda: cycle_data.filing_counts(symbols))
    _one_fact(facts, "news", lambda: cycle_data.news_counts(symbols, day))
    _one_fact(facts, "costs", lambda: cycle_data.average_costs(records))
    if leverage_enabled:
        _one_fact(facts, "market", lambda: cycle_data.market(day))
    return facts


def _one_fact(facts: dict[str, Any], name: str, load: Callable[[], Any]) -> None:
    try:
        facts[name] = load()
    except Exception as exc:
        logger.warning("daily fact %s unavailable error=%s", name, type(exc).__name__)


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
