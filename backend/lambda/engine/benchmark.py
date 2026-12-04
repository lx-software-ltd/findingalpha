"""Three indexes aligned to the ledger's first day, each starting at 100."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

_START = Decimal("100")
_KEPT = Decimal("0.70")


def indexes(spy: list[dict[str, Any]], bil: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Gross is the total return. Net keeps 70 percent of the dividend return. BIL is cash."""
    if not spy:
        return []
    rows: list[dict[str, str]] = []
    gross = _START
    net = _START
    cash = _START
    previous_spy = _decimal(spy[0]["close"])
    previous_bil = _decimal(bil[0]["close"]) if bil else Decimal("1")
    for index, day in enumerate(spy):
        close = _decimal(day["close"])
        dividend = _decimal(day.get("dividend"))
        if index and previous_spy > 0:
            price_return = close / previous_spy - 1
            dividend_return = dividend / previous_spy
            gross *= 1 + price_return + dividend_return
            net *= 1 + price_return + _KEPT * dividend_return
        if index and index < len(bil) and previous_bil > 0:
            cash *= _decimal(bil[index]["close"]) / previous_bil
        rows.append(
            {
                "date": str(day["date"]),
                "gross": format(gross, "f"),
                "net": format(net, "f"),
                "cash": format(cash, "f"),
            }
        )
        previous_spy = close
        if index < len(bil):
            previous_bil = _decimal(bil[index]["close"])
    return rows


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value or "0"))
