"""One company's inputs as of a date. Later facts and prices stay out."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import fundamentals_pit

_BALANCE_SHEET = frozenset(
    {
        "totalAssets",
        "currentAssets",
        "currentLiabilities",
        "totalLiabilities",
        "equity",
        "cash",
        "shortTermInvestments",
    }
)
_DEBT_FIELDS = ("longTermDebt", "shortTermDebt")


def build(
    symbol: str,
    cik: str,
    day: date | str,
    pit_rows: list[dict[str, Any]],
    adjusted_bars: list[dict[str, Any]],
    raw_close: float | None,
    shares_outstanding: float | None,
    sessions: list[Any] | None = None,
    splits: list[Any] | None = None,
    benchmark_bars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Trailing figures, stock averages, market cap, and closes on or before ``day``.

    ``sessions`` is the market calendar. Closes are aligned to it, and a
    session with no print keeps the previous close, so a gap does not move
    the 21, 200, and 252 session windows. Without it, one close is kept per
    date the symbol printed.
    """
    on = day.isoformat() if isinstance(day, date) else str(day)[:10]
    visible = fundamentals_pit.as_of(list(pit_rows), on)
    maps = fundamentals_pit.load_tag_maps()
    body: dict[str, Any] = {"symbol": symbol, "cik": cik, "asOf": on}
    for field in maps.get("flows") or {}:
        body[f"{field}_ttm"] = fundamentals_pit.ttm(visible, field, as_of=on)
    for field in maps.get("stocks") or {}:
        body[field] = fundamentals_pit.latest_stock(visible, field)
        body[f"{field}_avg"] = fundamentals_pit.average_stock(visible, field)
    _apply_debt_policy(body, visible)
    body["closes"] = _closes(adjusted_bars, on, sessions)
    if benchmark_bars is not None:
        stock, bench = _beta_closes(adjusted_bars, benchmark_bars, on, sessions)
        body["betaCloses"] = stock
        body["benchmarkCloses"] = bench
    if splits is not None:
        body["shares"] = _filed_shares(list(pit_rows), splits, on)
        body["sharesYearAgo"] = _shares_year_ago(list(pit_rows), splits, on)
    else:
        body["shares"] = shares_outstanding
    body["marketCap"] = _product(raw_close, shares_outstanding)
    body["enterpriseValue"] = _enterprise_value(body)
    return body


def _product(left: float | None, right: float | None) -> float | None:
    if left is None or right is None or isinstance(left, bool) or isinstance(right, bool):
        return None
    return float(left) * float(right)


def _enterprise_value(body: dict[str, Any]) -> float | None:
    market = body.get("marketCap")
    long_debt = body.get("longTermDebt")
    short_debt = body.get("shortTermDebt")
    cash = body.get("cash")
    if market is None or long_debt is None or short_debt is None or cash is None:
        return None
    # A missing short-term investment tag counts as zero. The owner accepted that on 4 Dec 2026.
    investments = body.get("shortTermInvestments")
    extra = 0.0 if investments is None else float(investments)
    value = float(market) + float(long_debt) + float(short_debt) - float(cash) - extra
    if value <= 0:
        return None
    return value


def _filed_shares(rows: list[dict[str, Any]], splits: list[Any], on: str) -> float | None:
    """The filing share count. A cover page and a cap-over-price fallback are not used."""
    import share_count

    try:
        day = date.fromisoformat(on)
    except ValueError:
        return None
    visible = fundamentals_pit.as_of(rows, on)
    chosen = share_count.shares_as_of(visible, splits, day)
    if chosen is None:
        return None
    return float(chosen["shares"])


def _shares_year_ago(rows: list[dict[str, Any]], splits: list[Any], on: str) -> float | None:
    """The filing share count a year earlier, restated into the units of ``on``."""
    import share_count

    try:
        day = date.fromisoformat(on)
    except ValueError:
        return None
    then = (day - timedelta(days=365)).isoformat()
    earlier = _filed_shares(rows, splits, then)
    if earlier is None:
        return None
    return earlier * share_count.split_factor(splits, date.fromisoformat(then), day)


def _statement_ends(rows: list[dict[str, Any]]) -> list[str]:
    ends = {str(row["end"]) for row in rows if row.get("kind") == "stock" and row.get("field") in _BALANCE_SHEET}
    return sorted(ends)


def _prior_statement(ends: list[str], latest: str) -> str | None:
    latest_day = date.fromisoformat(latest)
    target = latest_day - timedelta(days=365)
    earlier = [end for end in ends if end != latest and abs((date.fromisoformat(end) - target).days) <= 45]
    if not earlier:
        return None
    return min(earlier, key=lambda end: abs((date.fromisoformat(end) - target).days))


def _debt_on(rows: list[dict[str, Any]], field: str, end: str) -> float | None:
    found = [row for row in rows if row.get("field") == field and row.get("kind") == "stock" and row.get("end") == end]
    if not found:
        return None
    return float(max(found, key=lambda row: str(row.get("filed")))["value"])


def _apply_debt_policy(body: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """Follow the register when a debt tag is missing.

    ``unreportedDebt: zero`` means a balance sheet that never reports the
    tag, or drops it after an older statement, has zero of that debt.
    The average uses the same rule on the prior statement.
    """
    import methodology

    if methodology.unreported_debt() != "zero":
        return
    ends = _statement_ends(rows)
    if not ends:
        return
    latest = ends[-1]
    prior = _prior_statement(ends, latest)
    for field in _DEBT_FIELDS:
        filed_ends = [str(row.get("end")) for row in rows if row.get("field") == field and row.get("kind") == "stock"]
        newest = max(filed_ends) if filed_ends else None
        if newest is None or newest < latest:
            body[field] = 0
        on_latest = _debt_on(rows, field, latest)
        if on_latest is not None:
            body[field] = on_latest
        if prior is None or body.get(field) is None:
            continue
        on_prior = _debt_on(rows, field, prior)
        body[f"{field}_avg"] = (float(body[field]) + float(0 if on_prior is None else on_prior)) / 2


def _beta_closes(
    stock_bars: list[dict[str, Any]],
    benchmark_bars: list[dict[str, Any]],
    on: str,
    sessions: list[Any] | None,
) -> tuple[list[float | None], list[float | None]]:
    """Closes aligned by date. A session with no print stays empty."""
    stock = _close_map(stock_bars, on)
    benchmark = _close_map(benchmark_bars, on)
    if sessions:
        dates = [day for raw in sessions if (day := _day(raw)) is not None and day <= on]
    else:
        dates = sorted(set(stock) | set(benchmark))
    return [stock.get(day) for day in dates], [benchmark.get(day) for day in dates]


def _close_map(bars: list[dict[str, Any]], on: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        day = _day(bar.get("date"))
        close = bar.get("close")
        if day is None or day > on or isinstance(close, bool) or not isinstance(close, (int, float)):
            continue
        found[day] = float(close)
    return found


def _closes(
    bars: list[dict[str, Any]],
    on: str,
    sessions: list[Any] | None,
) -> list[float | None]:
    by_day: dict[str, float | None] = {}
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        day = _day(bar.get("date"))
        if day is None or day > on:
            continue
        close = bar.get("close")
        if isinstance(close, bool) or not isinstance(close, (int, float)):
            by_day[day] = None
        else:
            by_day[day] = float(close)
    if not sessions:
        return [by_day[day] for day in sorted(by_day)]
    series: list[float | None] = []
    last: float | None = None
    for raw in sessions:
        day = _day(raw)
        if day is None or day > on:
            continue
        if day in by_day and by_day[day] is not None:
            last = by_day[day]
        series.append(last)
    return series


def _day(value: object) -> str | None:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None:
        return None
    text = str(value)[:10]
    return text or None
