"""Reads behind a fact sheet. The same day reuses one cache."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import fact_sheet


def load(symbol: str, day: str, cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """Best-effort reads. A missing file is an empty list, not an error."""
    import config

    bucket = config.data_bucket_name()
    screen_day, universe = _once(cache, f"screen:{day}", lambda: _screen(bucket, day))
    score: dict[str, Any] = next((row for row in universe if str(row.get("symbol") or "") == symbol), {})
    return {
        "score": _with_ranks(score, universe),
        "prices": _price_facts(bucket, symbol, day, cache),
        "filings": _filings_in_window(bucket, symbol, str(score.get("cik") or ""), day, cache),
        "news": _news_in_window(bucket, symbol, day),
        "quarters": _quarter_rows(bucket, str(score.get("cik") or ""), day, cache),
        "registerHash": _once(cache, f"hash:{screen_day}", lambda: _screen_hash(screen_day)),
    }


def _once(cache: dict[str, Any] | None, key: str, loader: Any) -> Any:
    if cache is None:
        return loader()
    if key not in cache:
        cache[key] = loader()
    return cache[key]


def _parse(value: str) -> Any:
    return fact_sheet._parse(value)


def _float(value: Any) -> float | None:
    return fact_sheet._float(value)


def _screen(bucket: str, day: str) -> tuple[str, list[dict[str, Any]]]:
    import s3io
    import store

    rows = store.query_gsi1("SCREENS")
    dated = [row for row in rows if str(row.get("asOf") or row.get("gsi1sk") or "")[:10] <= day]
    if not dated:
        return "", []
    chosen = max(dated, key=lambda row: str(row.get("asOf") or row.get("gsi1sk") or ""))
    screen_day = str(chosen.get("asOf") or chosen.get("gsi1sk") or "")[:10]
    key = f"screens/date={screen_day}/scores.jsonl.gz"
    if not screen_day or not s3io.exists(bucket, key):
        return screen_day, []
    return screen_day, [row for row in s3io.get_jsonl_gz(bucket, key) if isinstance(row, dict)]


def _screen_hash(screen_day: str) -> str:
    import store

    if not screen_day:
        return ""
    meta = store.get(f"SCREEN#{screen_day}", "META") or {}
    return str(meta.get("registerHash") or "")


def _with_ranks(score: dict[str, Any], universe: list[dict[str, Any]]) -> dict[str, Any]:
    """A factor dict gains a sector median and a universe rank. Rank 1 is the highest value."""
    factors = score.get("factors")
    if not isinstance(factors, dict):
        return score
    sector = str(score.get("sector") or "")
    ranked = []
    for factor_id in sorted(factors):
        peers: list[float] = []
        sector_values: list[float] = []
        for row in universe:
            raw = row.get("factors")
            number = _float(raw.get(factor_id)) if isinstance(raw, dict) else None
            if number is None:
                continue
            peers.append(number)
            if sector and str(row.get("sector") or "") == sector:
                sector_values.append(number)
        value = _float(factors.get(factor_id))
        rank = None if value is None else 1 + sum(1 for peer in peers if peer > value)
        ranked.append(
            {
                "id": factor_id,
                "value": factors.get(factor_id),
                "sectorMedian": _median(sector_values),
                "rank": rank,
            }
        )
    updated = dict(score)
    updated["factors"] = ranked
    updated["universeSize"] = len(universe)
    return updated


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _price_facts(bucket: str, symbol: str, day: str, cache: dict[str, Any] | None) -> dict[str, float | None]:
    import factors_trend
    import snapshot

    sessions, bars = _once(cache, f"bars:{day}", lambda: _bars(bucket, day))
    series = snapshot._closes(bars.get(symbol) or [], day, sessions)
    return {
        "return1m": _total_return(series, 21),
        "return3m": _total_return(series, 63),
        "return12m": _total_return(series, 252),
        "distance200": factors_trend.above_sma200({"closes": series}, {}),
        "volatility252": factors_trend.volatility_252({"closes": series}, {}),
    }


def _bars(bucket: str, day: str) -> tuple[list[str], dict[str, list[dict[str, Any]]]]:
    import market_files

    sessions = market_files.sessions(bucket)
    _used, bars = market_files.closes_for_screen(bucket, day, sessions)
    return sessions, bars


def _total_return(series: list[float | None], sessions_back: int) -> float | None:
    if len(series) <= sessions_back:
        return None
    now = series[-1]
    then = series[-1 - sessions_back]
    if now is None or then is None or then == 0:
        return None
    return now / then - 1


def _news_in_window(bucket: str, symbol: str, day: str) -> list[dict[str, Any]]:
    import s3io

    start = (_parse(day) - timedelta(days=30)).isoformat()
    found = []
    prefix = f"news/symbol={symbol}/date="
    for key in s3io.list_keys(bucket, prefix):
        stamp = key.split("date=", 1)[-1][:10]
        if stamp < start or stamp > day:
            continue
        for row in s3io.get_jsonl_gz(bucket, key):
            if not isinstance(row, dict):
                continue
            item = dict(row)
            if not item.get("date"):
                item["date"] = str(item.get("createdAt") or stamp)[:10]
            found.append(item)
    return found


def _filings_in_window(
    bucket: str, symbol: str, cik: str, day: str, cache: dict[str, Any] | None
) -> list[dict[str, Any]]:
    wanted = cik.zfill(10) if cik else ""
    rows = _once(cache, f"filings:{day}", lambda: _filing_index(bucket, day))
    return [row for row in rows if _filing_matches(row, symbol, wanted)]


def _filing_index(bucket: str, day: str) -> list[dict[str, Any]]:
    import s3io

    start = (_parse(day) - timedelta(days=90)).isoformat()
    found = []
    for key in s3io.list_keys(bucket, "filings/date="):
        if "/index.jsonl.gz" not in key:
            continue
        stamp = key.split("date=", 1)[-1][:10]
        if stamp < start or stamp > day:
            continue
        for row in s3io.get_jsonl_gz(bucket, key):
            if not isinstance(row, dict):
                continue
            item = dict(row)
            item.setdefault("date", stamp)
            found.append(item)
    return found


def _filing_matches(row: dict[str, Any], symbol: str, cik: str) -> bool:
    if symbol and symbol in (row.get("symbols") or []):
        return True
    row_cik = str(row.get("cik") or "")
    return bool(cik) and row_cik.zfill(10) == cik


def _quarter_rows(bucket: str, cik: str, day: str, cache: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not cik:
        return []
    return _once(cache, f"quarters:{cik}:{day}", lambda: _quarter_table(bucket, cik, day))


def _quarter_table(bucket: str, cik: str, day: str) -> list[dict[str, Any]]:
    import s3io

    key = f"fundamentals/pit/cik={cik.zfill(10)}/facts.jsonl.gz"
    if not s3io.exists(bucket, key):
        return []
    import fundamentals_pit

    visible = fundamentals_pit.as_of([row for row in s3io.get_jsonl_gz(bucket, key) if isinstance(row, dict)], day)
    ends = sorted({str(row.get("end") or "")[:10] for row in visible if _is_quarter(row)})
    table = []
    for end in ends[-12:]:
        if not end:
            continue
        earlier = [item for item in ends if item < end]
        operating_cash = _quarter_cash(visible, "operatingCashFlow", end, earlier)
        capex = _quarter_cash(visible, "capex", end, earlier)
        table.append(
            {
                "periodEnd": end,
                "revenue": _flow(visible, "revenue", end),
                "operatingIncome": _flow(visible, "operatingIncome", end),
                "freeCashFlow": None if operating_cash is None or capex is None else operating_cash - capex,
                "netDebt": _net_debt(visible, end),
            }
        )
    return table


def _is_quarter(row: dict[str, Any]) -> bool:
    return row.get("kind") == "flow" and _period(row) == "quarter"


def _flow(rows: list[dict[str, Any]], field: str, end: str, classes: set[str] | None = None) -> float | None:
    wanted = classes or {"quarter"}
    matches = [
        row
        for row in rows
        if row.get("field") == field and str(row.get("end") or "")[:10] == end and _period(row) in wanted
    ]
    if not matches:
        return None
    return _float(matches[-1].get("value"))


def _period(row: dict[str, Any]) -> str | None:
    import fundamentals_pit

    start = fundamentals_pit._as_date(row.get("start"))
    end = fundamentals_pit._as_date(row.get("end"))
    if start is None or end is None:
        return None
    return fundamentals_pit.period_class(start, end)


def _quarter_cash(rows: list[dict[str, Any]], field: str, end: str, earlier: list[str]) -> float | None:
    """Quarter-length if present, otherwise this year's year-to-date less the prior period."""
    direct = _flow(rows, field, end)
    if direct is not None:
        return direct
    ytd = _flow(rows, field, end, {"half", "nine_months", "year"})
    if ytd is None:
        return None
    prev = max((item for item in earlier if item[:4] == end[:4]), default="")
    if not prev:
        return ytd
    prior = _flow(rows, field, prev, {"quarter", "half", "nine_months", "year"})
    if prior is None:
        return None
    return ytd - prior


def _net_debt(rows: list[dict[str, Any]], end: str) -> float | None:
    stocks = {
        str(row.get("field")): _float(row.get("value"))
        for row in rows
        if row.get("kind") == "stock" and str(row.get("end") or "")[:10] == end
    }
    if not any(name in stocks for name in ("longTermDebt", "shortTermDebt", "cash")):
        return None
    return (
        float(stocks.get("longTermDebt") or 0)
        + float(stocks.get("shortTermDebt") or 0)
        - float(stocks.get("cash") or 0)
    )
