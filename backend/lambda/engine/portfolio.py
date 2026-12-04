"""Turn active theses into target weights and whole-share trades."""

from __future__ import annotations

import math
from typing import Any

_DUST = 1e-9


def build_target(
    theses: list[dict[str, Any]],
    screen_rows: list[dict[str, Any]],
    sectors: dict[str, str],
    level: float,
    register: dict[str, Any],
) -> dict[str, float]:
    """Weights by symbol. Names are chosen in a fixed order, then capped."""
    rules = register["portfolio"]
    composite = {str(row["symbol"]): float(row.get("composite") or 0) for row in screen_rows}
    minimum = int(rules["minConvictionToBuy"])
    candidates = [
        thesis
        for thesis in theses
        if thesis.get("decision") in {"buy", "hold"}
        and thesis.get("status", "active") == "active"
        and thesis.get("positionEffect") != "pass"
        and int(thesis.get("conviction") or 0) >= minimum
    ]
    candidates.sort(
        key=lambda thesis: (
            -int(thesis["conviction"]),
            -composite.get(str(thesis["symbol"]), 0.0),
            str(thesis["symbol"]),
        )
    )
    room = float(rules["maxSectorWeight"]) / float(rules["maxPositionWeightAtBuy"])
    chosen: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for thesis in candidates:
        if len(chosen) >= int(rules["maxPositions"]):
            break
        sector = sectors.get(str(thesis["symbol"]), "")
        if counts.get(sector, 0) + 1 > room + _DUST:
            continue
        chosen.append(thesis)
        counts[sector] = counts.get(sector, 0) + 1
    multipliers = rules["convictionMultipliers"]
    raw = {str(thesis["symbol"]): float(multipliers[str(int(thesis["conviction"]))]) for thesis in chosen}
    exposure = max(0.0, float(level) - float(rules["cashBufferWeight"]))
    total = sum(raw.values())
    weights = {symbol: (value / total * exposure if total else 0.0) for symbol, value in raw.items()}
    _cap_names(weights, float(rules["maxPositionWeightAtBuy"]))
    sector_cap = float(rules["maxSectorWeight"]) * float(level)
    _cap_sectors(weights, sectors, sector_cap)
    return weights


def under_invested(weights: dict[str, float], register: dict[str, Any]) -> bool:
    """Fewer than the minimum number of names. The book stays less invested."""
    return len(weights) < int(register["portfolio"]["minPositions"])


def diff(
    target: dict[str, float],
    positions: dict[str, float],
    equity: float,
    prices: dict[str, float],
    register: dict[str, Any],
    theses: dict[str, dict[str, Any]],
    *,
    reason: str = "rebalance",
) -> list[dict[str, Any]]:
    """Sells, then buys. A name without a thesis, or marked exit, is sold in full."""
    rules = register["portfolio"]
    minimum = float(rules["minTradeWeight"])
    sells: list[dict[str, Any]] = []
    buys: list[dict[str, Any]] = []
    for symbol in sorted(set(target) | set(positions)):
        held = float(positions.get(symbol, 0))
        price = prices.get(symbol)
        if price is None or price <= 0 or equity <= 0:
            continue
        thesis = theses.get(symbol)
        exiting = held > 0 and (thesis is None or thesis.get("status") == "exit")
        if exiting:
            sells.append(_intent(symbol, "sell", held, held * price / equity, "thesis_exit"))
            continue
        target_qty = math.floor(float(target.get(symbol, 0)) * equity / price)
        delta = target_qty - held
        if delta == 0:
            continue
        change = abs(delta) * price / equity
        if change + _DUST < minimum:
            continue
        if delta < 0:
            sells.append(_intent(symbol, "sell", -delta, change, reason))
        else:
            buys.append(_intent(symbol, "buy", delta, change, reason))
    _limit_turnover(buys, sells, prices, equity, float(rules["maxMonthlyTurnover"]))
    return sells + [item for item in buys if item["quantity"] > 0]


def _cap_names(weights: dict[str, float], cap: float) -> None:
    for _ in range(len(weights) + 1):
        excess = 0.0
        free = [symbol for symbol, weight in weights.items() if weight < cap - _DUST]
        for symbol, weight in list(weights.items()):
            if weight > cap:
                excess += weight - cap
                weights[symbol] = cap
        if excess <= _DUST or not free:
            return
        base = sum(weights[symbol] for symbol in free)
        if base <= _DUST:
            return
        for symbol in free:
            weights[symbol] += excess * weights[symbol] / base


def _cap_sectors(weights: dict[str, float], sectors: dict[str, str], cap: float) -> None:
    grouped: dict[str, list[str]] = {}
    for symbol in weights:
        grouped.setdefault(sectors.get(symbol, ""), []).append(symbol)
    for names in grouped.values():
        total = sum(weights[symbol] for symbol in names)
        if total > cap > 0:
            scale = cap / total
            for symbol in names:
                weights[symbol] *= scale


def _limit_turnover(
    buys: list[dict[str, Any]],
    sells: list[dict[str, Any]],
    prices: dict[str, float],
    equity: float,
    maximum: float,
) -> None:
    exit_cash = sum(item["quantity"] * prices[item["symbol"]] for item in sells if item["reason"] == "thesis_exit")
    buy_value = sum(item["quantity"] * prices[item["symbol"]] for item in buys)
    if buy_value <= 0:
        return
    unfunded = max(0.0, buy_value - exit_cash)
    cap = maximum * equity
    if unfunded <= cap:
        return
    scale = (cap + exit_cash) / buy_value
    for item in buys:
        item["quantity"] = math.floor(item["quantity"] * scale)


def _intent(symbol: str, side: str, quantity: float, weight: float, reason: str) -> dict[str, Any]:
    return {"symbol": symbol, "side": side, "quantity": quantity, "weight": weight, "reason": reason}
