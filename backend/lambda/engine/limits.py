"""Checks that nothing else may weaken. A buy cannot leave exposure above the cap."""

from __future__ import annotations

import math
from typing import Any

HARD_LEVERAGE_CAP = 1.5
_ROUNDING = 0.005
_DUST = 1e-9


def check_batch(
    equity: float,
    positions: dict[str, float],
    orders: list[dict[str, Any]],
    prices: dict[str, float],
    register: dict[str, Any],
    target_level: float,
    *,
    universe: set[str],
    sectors: dict[str, str],
    buys_halted: bool,
) -> list[str]:
    """Violations after every order fills. Share counts in, prices in dollars.

    Checks on gross exposure, position weight, and sector weight run only
    when the batch contains a buy. A sale is not blocked for exposure that
    is already high. The half-percent allowance applies to gross exposure
    only.
    """
    if not math.isfinite(equity) or equity <= 0:
        return ["equity_not_positive"]
    violations: list[str] = []
    resulting = {symbol: float(quantity) for symbol, quantity in positions.items()}
    sold: set[str] = set()
    bought: set[str] = set()
    has_buy = False
    for index, order in enumerate(orders):
        symbol = str(order.get("symbol") or "")
        side = order.get("side")
        shares = _shares(order.get("quantity"))
        if shares is None or side not in ("buy", "sell") or not symbol:
            _add(violations, f"bad_order:{index}:{symbol or '?'}")
            continue
        signed = shares if side == "buy" else -shares
        resulting[symbol] = resulting.get(symbol, 0.0) + signed
        if side == "sell":
            sold.add(symbol)
        else:
            has_buy = True
            bought.add(symbol)
        thesis = order.get("thesisId")
        exiting = side == "sell" and order.get("reason") == "thesis_exit"
        if not exiting and (not isinstance(thesis, str) or not thesis.strip()):
            _add(violations, f"missing_thesis:{symbol}")
        price = _price(prices, symbol)
        if price is None:
            _add(violations, f"missing_price:{symbol}")
        elif side == "buy" and shares * price / equity > float(register["execution"]["maxOrderWeight"]):
            # A sale is how a position that grew past the cap gets out.
            _add(violations, f"order_too_large:{symbol}")
        if side == "buy" and symbol not in universe:
            _add(violations, f"outside_universe:{symbol}")
    for symbol, quantity in resulting.items():
        if quantity < -_DUST:
            _add(violations, f"negative_quantity:{symbol}")
        if quantity > _DUST and symbol not in universe and symbol not in sold:
            _add(violations, f"outside_universe:{symbol}")
    if len(orders) > int(register["execution"]["maxOrdersPerDay"]):
        _add(violations, "too_many_orders")
    rotation = register.get("leverage", {}).get("haltBuysFundsRotation", True) is not False
    if has_buy and buys_halted and not (rotation and _funded(orders, prices, equity)):
        _add(violations, "buys_halted")
    if not has_buy:
        return violations
    for code in _weights(equity, resulting, prices, sectors, register, float(target_level), bought):
        _add(violations, code)
    return violations


def _shares(quantity: object) -> float | None:
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
        return None
    shares = float(quantity)
    if not math.isfinite(shares) or shares <= 0:
        return None
    return shares


def _price(prices: dict[str, float], symbol: str) -> float | None:
    value = prices.get(symbol)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    price = float(value)
    if not math.isfinite(price) or price <= 0:
        return None
    return price


def _weights(
    equity: float,
    resulting: dict[str, float],
    prices: dict[str, float],
    sectors: dict[str, str],
    register: dict[str, Any],
    target_level: float,
    bought: set[str],
) -> list[str]:
    violations: list[str] = []
    cap = min(target_level, float(register["leverage"]["hardCap"]), HARD_LEVERAGE_CAP)
    gross = 0.0
    by_sector: dict[str, float] = {}
    hard = float(register["portfolio"]["maxPositionWeightHard"])
    for symbol, quantity in resulting.items():
        if quantity <= _DUST:
            continue
        price = _price(prices, symbol)
        if price is None:
            _add(violations, f"missing_price:{symbol}")
            continue
        value = quantity * price
        gross += value
        if value / equity > hard + _DUST:
            _add(violations, f"position:{symbol}")
        sector = sectors.get(symbol)
        if not sector:
            # A holding this batch does not buy can still be sold. It must not
            # stop the rest of the batch, including a delisted name.
            if symbol in bought:
                _add(violations, f"missing_sector:{symbol}")
            continue
        by_sector[sector] = by_sector.get(sector, 0.0) + value
    if gross / equity > cap + _ROUNDING:
        _add(violations, "exposure")
    sector_cap = float(register["portfolio"]["maxSectorWeight"]) * target_level
    for sector, value in by_sector.items():
        if value / equity > sector_cap + _DUST:
            _add(violations, f"sector:{sector}")
    return violations


def _funded(orders: list[dict[str, Any]], prices: dict[str, float], equity: float) -> bool:
    """True when the buys in this batch cost no more than the sales in it."""
    buy_value = 0.0
    sell_value = 0.0
    for order in orders:
        price = _price(prices, str(order.get("symbol") or ""))
        shares = _shares(order.get("quantity"))
        if price is None or shares is None:
            continue
        if order.get("side") == "buy":
            buy_value += shares * price
        elif order.get("side") == "sell":
            sell_value += shares * price
    return buy_value <= sell_value + max(equity, 0.0) * 0.005


def _add(violations: list[str], code: str) -> None:
    if code not in violations:
        violations.append(code)
