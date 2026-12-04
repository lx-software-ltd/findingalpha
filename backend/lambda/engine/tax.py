"""Withholding and the contingent estate figure. The estate line is not a cost."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

LABEL = "Contingent exposure, not a cost"


def withholding(gross_dividend: Any, register: dict[str, Any]) -> Decimal:
    """The register's share of a cash dividend."""
    return _decimal(gross_dividend) * _decimal(register["tax"]["dividendWithholdingRate"])


def estate_exposure(us_stock_value: Any, register: dict[str, Any]) -> Decimal:
    """Tax on the US stock value, minus the tax on the exemption.

    The credit is the Table A tax on the exemption, not a flat rate on the excess.
    """
    estate = register["tax"]["estate"]
    value = _decimal(us_stock_value)
    tax = _table(value, estate["brackets"])
    credit = _table(_decimal(estate["exemptionUsd"]), estate["brackets"])
    return max(Decimal("0"), tax - credit)


def _table(value: Decimal, brackets: list[dict[str, Any]]) -> Decimal:
    chosen = brackets[0]
    for row in brackets:
        if value > _decimal(row["over"]):
            chosen = row
    excess = value - _decimal(chosen["over"])
    return _decimal(chosen["base"]) + excess * _decimal(chosen["rate"])


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value or "0"))
