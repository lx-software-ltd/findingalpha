"""Prices, sectors, and daily facts for the paper cycle. A missing file is an empty result."""

from __future__ import annotations

from typing import Any

import config
import market_files
import s3io

_FORMS = frozenset({"8-K", "10-Q", "10-K"})


def sectors() -> dict[str, str]:
    """Symbol to sector from the newest universe file."""
    bucket = config.data_bucket_name()
    keys = sorted(key for key in s3io.list_keys(bucket, "universe/date=") if key.endswith("/members.jsonl.gz"))
    if not keys:
        return {}
    found: dict[str, str] = {}
    for row in s3io.get_jsonl_gz(bucket, keys[-1]):
        if isinstance(row, dict) and row.get("symbol"):
            found[str(row["symbol"])] = str(row.get("sector") or "")
    return found


def market(today: str) -> dict[str, float] | None:
    """SPY state on the last session before ``today``. Missing history is None."""
    import leverage

    bucket = config.data_bucket_name()
    sessions = market_files.sessions(bucket)
    prior = [day for day in sessions if day <= today]
    if not prior:
        return None
    _used, bars = market_files.closes_for_screen(bucket, prior[-1], sessions)
    closes = [float(bar["close"]) for bar in bars.get("SPY") or [] if _close(bar)]
    return leverage.market_state(closes)


def factor_snapshots(symbols: set[str]) -> dict[str, dict[str, Any]]:
    """Factor values and rank for the named symbols from the newest screen."""
    if not symbols:
        return {}
    rows = _screen_rows()
    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if symbol not in symbols:
            continue
        found[symbol] = {
            "roic": row.get("roic"),
            "netDebtToEbitda": row.get("netDebtToEbitda"),
            "fcfMargin": row.get("fcfMargin"),
            "compositeRank": row.get("rank"),
        }
    return found


def screen_rows(symbols: set[str] | None = None) -> list[dict[str, Any]]:
    """Ranked screen rows, plus any named symbol even when it has no rank."""
    wanted = symbols or set()
    rows: list[dict[str, Any]] = []
    for row in _screen_rows():
        symbol = str(row.get("symbol") or "")
        if not symbol:
            continue
        if not isinstance(row.get("rank"), int) and symbol not in wanted:
            continue
        rows.append(
            {
                "symbol": symbol,
                "composite": row.get("composite"),
                "sector": row.get("sector") or "",
                "rank": row.get("rank"),
            }
        )
    return rows


def average_costs(records: Any) -> dict[str, Any]:
    """Average buy price of the shares still held. A flat exit starts the next lot over."""
    from decimal import Decimal

    paid: dict[str, Decimal] = {}
    shares: dict[str, Decimal] = {}
    entries = [
        entry
        for entry in records.query_pk("PORTFOLIO#paper", "LEDGER#")
        if entry.get("type") in {"buy", "sell"} and entry.get("symbol")
    ]
    entries.sort(key=lambda entry: (str(entry.get("ts") or ""), str(entry.get("sk") or "")))
    for entry in entries:
        symbol = str(entry["symbol"])
        quantity = _decimal(entry.get("quantity"))
        if quantity <= 0:
            continue
        held = shares.get(symbol, Decimal("0"))
        cost = paid.get(symbol, Decimal("0"))
        if entry.get("type") == "sell":
            sold = min(quantity, held)
            if held > 0 and sold > 0:
                cost = cost * (held - sold) / held
            held -= sold
            if held <= 0:
                held = Decimal("0")
                cost = Decimal("0")
        else:
            price = _decimal(entry.get("price"))
            if price <= 0:
                continue
            held += quantity
            cost += quantity * price
        shares[symbol] = held
        paid[symbol] = cost
    return {symbol: paid[symbol] / shares[symbol] for symbol in shares if shares[symbol] > 0}


def filing_counts(symbols: set[str]) -> dict[str, int]:
    """How many recent 8-K, 10-Q, or 10-K rows name a held symbol."""
    if not symbols:
        return {}
    bucket = config.data_bucket_name()
    keys = sorted(key for key in s3io.list_keys(bucket, "filings/date=") if key.endswith("/index.jsonl.gz"))
    if not keys:
        return {}
    by_cik = _ciks(bucket, symbols)
    counts: dict[str, int] = {}
    for row in s3io.get_jsonl_gz(bucket, keys[-1]):
        if not isinstance(row, dict) or str(row.get("form") or "") not in _FORMS:
            continue
        symbol = str(row.get("symbol") or "") or by_cik.get(str(row.get("cik") or ""), "")
        if symbol in symbols:
            counts[symbol] = counts.get(symbol, 0) + 1
    return counts


def news_counts(symbols: set[str], day: str) -> dict[str, int]:
    """Stories stored for one session. A symbol with no file is left out."""
    if not symbols or not day:
        return {}
    bucket = config.data_bucket_name()
    counts: dict[str, int] = {}
    for symbol in sorted(symbols):
        key = f"news/symbol={symbol}/date={day}.jsonl.gz"
        if not s3io.exists(bucket, key):
            continue
        rows = [row for row in s3io.get_jsonl_gz(bucket, key) if isinstance(row, dict)]
        if rows:
            counts[symbol] = len(rows)
    return counts


def news_symbols() -> list[str]:
    """Held names plus the shortlist, so the morning ingest stores their news."""
    import ledger
    import store

    held = [symbol for symbol, quantity in ledger.positions(store).items() if quantity]
    ranked = [row for row in screen_rows() if isinstance(row.get("rank"), int)]
    ranked.sort(key=lambda row: int(row["rank"]))
    short = [str(row["symbol"]) for row in ranked[:60]]
    return list(dict.fromkeys([*held, *short]))


def _screen_rows() -> list[dict[str, Any]]:
    import store

    bucket = config.data_bucket_name()
    latest = store.query_gsi1_latest("SCREENS", 1)
    if not latest:
        return []
    key = f"screens/date={latest[0].get('asOf')}/scores.jsonl.gz"
    if not s3io.exists(bucket, key):
        return []
    return [row for row in s3io.get_jsonl_gz(bucket, key) if isinstance(row, dict)]


def _ciks(bucket: str, symbols: set[str]) -> dict[str, str]:
    keys = sorted(key for key in s3io.list_keys(bucket, "universe/date=") if key.endswith("/members.jsonl.gz"))
    if not keys:
        return {}
    found: dict[str, str] = {}
    for row in s3io.get_jsonl_gz(bucket, keys[-1]):
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "")
        cik = str(row.get("cik") or "")
        if symbol in symbols and cik:
            found[cik] = symbol
    return found


def _close(bar: dict[str, Any]) -> bool:
    close = bar.get("close")
    return not isinstance(close, bool) and isinstance(close, (int, float)) and float(close) > 0


def _decimal(value: object) -> Any:
    from decimal import Decimal

    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
