"""Numbered facts for one company on one date. Ids are stable for the same inputs."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

_PERCENT = ("margin", "roic", "yield", "growth", "return")
_PRICE_FIELDS = (
    ("return1m", "1-month total return"),
    ("return3m", "3-month total return"),
    ("return12m", "12-month total return"),
    ("distance200", "Distance from the 200-day average"),
    ("volatility252", "volatility252"),
)
_QUARTER_FIELDS = (
    ("revenue", "Revenue"),
    ("operatingIncome", "Operating income"),
    ("freeCashFlow", "Free cash flow"),
    ("netDebt", "Net debt"),
)


def build(
    symbol: str,
    day: str,
    *,
    score: dict[str, Any] | None = None,
    prices: dict[str, Any] | None = None,
    filings: list[dict[str, Any]] | None = None,
    news: list[dict[str, Any]] | None = None,
    quarters: list[dict[str, Any]] | None = None,
    register_hash: str | None = None,
) -> dict[str, Any]:
    """The sheet the prompt renders. Nothing dated after ``day`` is included."""
    loaded = _load(symbol, day) if score is None and prices is None and filings is None and news is None else {}
    return assemble(
        symbol,
        day,
        score=score if score is not None else loaded.get("score") or {},
        prices=prices if prices is not None else loaded.get("prices") or {},
        filings=filings if filings is not None else loaded.get("filings") or [],
        news=news if news is not None else loaded.get("news") or [],
        quarters=quarters if quarters is not None else loaded.get("quarters") or [],
        register_hash=register_hash if register_hash is not None else str(loaded.get("registerHash") or ""),
    )


def assemble(
    symbol: str,
    day: str,
    *,
    score: dict[str, Any],
    prices: dict[str, Any],
    filings: list[dict[str, Any]],
    news: list[dict[str, Any]],
    quarters: list[dict[str, Any]],
    register_hash: str,
) -> dict[str, Any]:
    as_of = _parse(day)
    facts: list[dict[str, str]] = []
    for factor in _factors(score):
        facts.append(
            {
                "id": f"F{len(facts) + 1}",
                "label": str(factor["id"]),
                "value": _factor_value(str(factor["id"]), factor.get("value")),
                "sectorMedian": _factor_value(str(factor["id"]), factor.get("sectorMedian")),
                "rank": _rank(factor.get("rank")),
            }
        )
    raw_groups = score.get("groups")
    groups: dict[str, Any] = raw_groups if isinstance(raw_groups, dict) else {}
    for name in sorted(str(key) for key in groups):
        facts.append(_plain(f"F{len(facts) + 1}", f"Group {name}", _number(groups.get(name))))
    facts.append(_plain(f"F{len(facts) + 1}", "Composite", _number(score.get("composite"))))
    facts.append(_plain(f"F{len(facts) + 1}", "Rank", _rank(score.get("rank"))))
    facts.append(_plain(f"F{len(facts) + 1}", "Market cap", _money(score.get("marketCap"))))
    for quarter in _quarters(quarters, as_of):
        period = str(quarter.get("periodEnd") or "")
        for field, label in _QUARTER_FIELDS:
            facts.append(_plain(f"F{len(facts) + 1}", f"{label} {period}", _money(quarter.get(field))))
    price_rows = [
        {"id": f"P{index}", "label": label, "value": _percent(prices.get(field))}
        for index, (field, label) in enumerate(_PRICE_FIELDS, start=1)
    ]
    filing_rows = [
        {"id": f"E{index}", "form": str(item.get("form") or ""), "date": str(item.get("date") or "")}
        for index, item in enumerate(_filings(filings, as_of), start=1)
    ]
    news_rows = []
    for index, item in enumerate(_news(news, as_of), start=1):
        news_rows.append(
            {
                "id": f"N{index}",
                "date": str(item.get("date") or ""),
                "source": str(item.get("source") or ""),
                "headline": str(item.get("headline") or ""),
                "summary": str(item.get("summary") or "")[:300],
            }
        )
    digest = register_hash or _register_hash()
    size = score.get("universeSize")
    return {
        "symbol": symbol,
        "asOf": day,
        "registerHash": digest,
        "sector": str(score.get("sector") or ""),
        "name": str(score.get("name") or ""),
        "universeSize": int(size) if isinstance(size, int) and not isinstance(size, bool) else 0,
        "facts": facts,
        "prices": price_rows,
        "filings": filing_rows,
        "news": news_rows,
    }


def _factors(score: dict[str, Any]) -> list[dict[str, Any]]:
    raw = score.get("factors")
    if isinstance(raw, dict):
        return [{"id": key, "value": raw[key]} for key in sorted(raw)]
    if not isinstance(raw, list):
        return []
    rows = [item for item in raw if isinstance(item, dict) and item.get("id")]
    return sorted(rows, key=lambda item: str(item.get("id")))


def _plain(fact_id: str, label: str, value: str) -> dict[str, str]:
    return {"id": fact_id, "label": label, "value": value, "sectorMedian": "", "rank": ""}


def _quarters(rows: list[dict[str, Any]], as_of: date) -> list[dict[str, Any]]:
    kept = [row for row in rows if isinstance(row, dict) and _on_or_before(row.get("periodEnd"), as_of)]
    kept.sort(key=lambda row: str(row.get("periodEnd") or ""))
    return kept[-12:]


def _filings(rows: list[dict[str, Any]], as_of: date) -> list[dict[str, Any]]:
    start = as_of - timedelta(days=90)
    kept = [row for row in rows if isinstance(row, dict) and _in_window(row.get("date"), start, as_of)]
    kept.sort(key=lambda row: (str(row.get("date") or ""), str(row.get("form") or "")))
    return kept


def _news(rows: list[dict[str, Any]], as_of: date) -> list[dict[str, Any]]:
    start = as_of - timedelta(days=30)
    kept = [row for row in rows if isinstance(row, dict) and _in_window(row.get("date"), start, as_of)]
    kept.sort(key=lambda row: (str(row.get("date") or ""), str(row.get("headline") or "")))
    return kept[:15]


def _on_or_before(value: Any, as_of: date) -> bool:
    parsed = _maybe(value)
    return parsed is not None and parsed <= as_of


def _in_window(value: Any, start: date, as_of: date) -> bool:
    parsed = _maybe(value)
    return parsed is not None and start <= parsed <= as_of


def _maybe(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _parse(value: str) -> date:
    return date.fromisoformat(value[:10])


def _factor_value(factor_id: str, value: Any) -> str:
    number = _float(value)
    if factor_id == "roic" and number is not None and abs(number) > 1:
        return "not meaningful"
    if any(part in factor_id.lower() for part in _PERCENT):
        return _percent(value)
    return _number(value)


def _percent(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "unknown"
    return f"{number * 100:.1f}%"


def _number(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "unknown"
    return f"{number:.2f}"


def _rank(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "unknown"
    return str(int(value))


def _money(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "unknown"
    sign = "-" if number < 0 else ""
    amount = abs(number)
    if amount >= 1_000_000_000:
        return f"{sign}${amount / 1_000_000_000:.2f}B"
    if amount >= 1_000_000:
        return f"{sign}${amount / 1_000_000:.2f}M"
    return f"{sign}${amount:.2f}"


def _float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _register_hash() -> str:
    import methodology

    return methodology.register_hash(methodology.load())


def _load(symbol: str, day: str) -> dict[str, Any]:
    """Best-effort reads. A missing file is an empty list, not an error."""
    import config

    bucket = config.data_bucket_name()
    screen_day, universe = _screen(bucket, day)
    score = next((row for row in universe if str(row.get("symbol") or "") == symbol), {})
    return {
        "score": _with_ranks(score, universe),
        "prices": _price_facts(bucket, symbol, day),
        "filings": _filings_in_window(bucket, symbol, str(score.get("cik") or ""), day),
        "news": _news_in_window(bucket, symbol, day),
        "quarters": _quarter_rows(bucket, str(score.get("cik") or ""), day),
        "registerHash": _screen_hash(screen_day),
    }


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


def _price_facts(bucket: str, symbol: str, day: str) -> dict[str, float | None]:
    import factors_trend
    import market_files
    import snapshot

    sessions = market_files.sessions(bucket)
    _used, bars = market_files.closes_for_screen(bucket, day, sessions)
    series = snapshot._closes(bars.get(symbol) or [], day, sessions)
    return {
        "return1m": _total_return(series, 21),
        "return3m": _total_return(series, 63),
        "return12m": _total_return(series, 252),
        "distance200": factors_trend.above_sma200({"closes": series}, {}),
        "volatility252": factors_trend.volatility_252({"closes": series}, {}),
    }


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


def _filings_in_window(bucket: str, symbol: str, cik: str, day: str) -> list[dict[str, Any]]:
    import s3io

    start = (_parse(day) - timedelta(days=90)).isoformat()
    wanted = cik.zfill(10) if cik else ""
    found = []
    for key in s3io.list_keys(bucket, "filings/date="):
        if "/index.jsonl.gz" not in key:
            continue
        stamp = key.split("date=", 1)[-1][:10]
        if stamp < start or stamp > day:
            continue
        for row in s3io.get_jsonl_gz(bucket, key):
            if not isinstance(row, dict) or not _filing_matches(row, symbol, wanted):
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


def _quarter_rows(bucket: str, cik: str, day: str) -> list[dict[str, Any]]:
    import s3io

    if not cik:
        return []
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
