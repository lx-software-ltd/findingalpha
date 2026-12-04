"""Numbered facts for one company on one date. Ids are stable for the same inputs."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

_PERCENT = ("margin", "roic", "yield", "growth", "return", "issuance")
_LABELS = {
    "beta252": "Beta (1y)",
    "fcfYieldAfterStockPay": "Free cash flow yield after stock pay",
    "netShareIssuance12m": "Net share issuance",
}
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
    cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The sheet the prompt renders. Nothing dated after ``day`` is included."""
    loaded: dict[str, Any] = {}
    if score is None and prices is None and filings is None and news is None:
        import fact_sheet_load

        loaded = fact_sheet_load.load(symbol, day, cache)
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
                "label": _LABELS.get(str(factor["id"]), str(factor["id"])),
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
    kept = _quarters(quarters, as_of)
    for quarter in kept:
        period = str(quarter.get("periodEnd") or "")
        for field, label in _QUARTER_FIELDS:
            facts.append(_plain(f"F{len(facts) + 1}", f"{label} {period}", _money(quarter.get(field))))
    if kept:
        for label, field in _TRENDS:
            facts.append(_plain(f"F{len(facts) + 1}", label, _percent(_year_change(kept, field))))
    price_rows = [
        {"id": f"P{index}", "label": label, "value": _percent(prices.get(field))}
        for index, (field, label) in enumerate(_PRICE_FIELDS, start=1)
    ]
    filing_rows = [
        {"id": f"E{index}", "form": _form_label(item), "date": str(item.get("date") or "")}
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


def _form_label(item: dict[str, Any]) -> str:
    form = str(item.get("form") or "")
    items = item.get("items")
    if form in {"8-K", "8-K/A"} and isinstance(items, list) and "2.02" in items:
        return f"{form}, results"
    return form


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


_TRENDS = (
    ("Revenue vs a year earlier", "revenue"),
    ("Operating income vs a year earlier", "operatingIncome"),
)
_SHARED: dict[str, dict[str, Any]] = {}


def shared_cache(day: str) -> dict[str, Any]:
    """One cache for a sheet date. The next date drops it."""
    if day not in _SHARED:
        _SHARED.clear()
        _SHARED[day] = {}
    return _SHARED[day]


def _year_change(quarters: list[dict[str, Any]], field: str) -> float | None:
    """Latest reported quarters against the same quarters a year earlier.

    Needs two matched quarters. A prior total at or below zero is unknown.
    """
    values: dict[str, float] = {}
    for row in quarters:
        end = str(row.get("periodEnd") or "")[:10]
        number = _float(row.get(field))
        if len(end) == 10 and number is not None:
            values[end] = number
    if not values:
        return None
    last = max(values)
    cutoff = _shift_year(last, -1)
    recent = prior = 0.0
    pairs = 0
    for end, value in values.items():
        if end <= cutoff:
            continue
        previous = _shift_year(end, -1)
        if previous not in values:
            continue
        recent += value
        prior += values[previous]
        pairs += 1
    if pairs < 2 or prior <= 0:
        return None
    return recent / prior - 1


def _shift_year(day: str, years: int) -> str:
    parsed = date.fromisoformat(day[:10])
    try:
        shifted = parsed.replace(year=parsed.year + years)
    except ValueError:
        shifted = parsed.replace(year=parsed.year + years, day=28)
    return shifted.isoformat()


def _register_hash() -> str:
    import methodology

    return methodology.register_hash(methodology.load())
