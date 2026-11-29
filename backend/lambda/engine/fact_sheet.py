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
    return {
        "symbol": symbol,
        "asOf": day,
        "registerHash": digest,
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
    import s3io
    import store

    bucket = config.data_bucket_name()
    found: dict[str, Any] = {"score": {}, "prices": {}, "filings": [], "news": [], "quarters": []}
    meta = store.query_gsi1_latest("SCREENS", 1)
    if meta:
        screen_day = str(meta[0].get("asOf") or meta[0].get("gsi1sk") or "")
        key = f"screens/date={screen_day}/scores.jsonl.gz"
        if screen_day and s3io.exists(bucket, key):
            for row in s3io.get_jsonl_gz(bucket, key):
                if str(row.get("symbol") or "") == symbol:
                    found["score"] = row
                    break
    news_key = f"news/symbol={symbol}/date={day}.jsonl.gz"
    if s3io.exists(bucket, news_key):
        found["news"] = list(s3io.get_jsonl_gz(bucket, news_key))
    filing_key = f"filings/date={day}/index.jsonl.gz"
    if s3io.exists(bucket, filing_key):
        found["filings"] = [
            row for row in s3io.get_jsonl_gz(bucket, filing_key) if symbol in (row.get("symbols") or [])
        ]
    return found
