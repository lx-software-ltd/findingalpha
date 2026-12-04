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
    held: dict[str, float] | None = None,
    *,
    apply_vetoes: bool = True,
    require_thesis: bool = True,
) -> dict[str, float]:
    """Weights by symbol. A screen with ranks picks the book. Otherwise conviction does."""
    if any(isinstance(row.get("rank"), int) for row in screen_rows):
        return _ranked_target(theses, screen_rows, sectors, level, register, held or {}, apply_vetoes, require_thesis)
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
    require_citations: bool = False,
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
        elif require_citations and not _cited(thesis or {}):
            continue
        else:
            buys.append(_intent(symbol, "buy", delta, change, reason))
    invested = sum(float(positions.get(symbol, 0)) * float(prices.get(symbol) or 0) for symbol in positions)
    if equity > 0 and invested / equity > 0.05:
        _limit_turnover(buys, sells, prices, equity, float(rules["maxMonthlyTurnover"]))
    return sells + [item for item in buys if item["quantity"] > 0]


def limit_buys_to_sell_proceeds(intents: list[dict[str, Any]], prices: dict[str, float]) -> list[dict[str, Any]]:
    """Scale buys down to the cash the sales in the same list raise."""
    sells = [item for item in intents if item["side"] == "sell"]
    buys = [item for item in intents if item["side"] == "buy"]
    proceeds = sum(item["quantity"] * prices[item["symbol"]] for item in sells)
    buy_value = sum(item["quantity"] * prices[item["symbol"]] for item in buys)
    if buy_value <= proceeds or buy_value <= 0:
        return intents
    if proceeds <= 0:
        return sells
    scale = proceeds / buy_value
    kept: list[dict[str, Any]] = []
    for item in buys:
        item["quantity"] = math.floor(item["quantity"] * scale)
        if item["quantity"] > 0:
            kept.append(item)
    return sells + kept


def _ranked_target(
    theses: list[dict[str, Any]],
    screen_rows: list[dict[str, Any]],
    sectors: dict[str, str],
    level: float,
    register: dict[str, Any],
    held: dict[str, float],
    apply_vetoes: bool,
    require_thesis: bool,
) -> dict[str, float]:
    """Top ranks, equal weight. A held name stays until its rank falls past the band.

    The committee removes a name only with an avoid that cites a source, or
    with a thesis already marked exit. An avoid without a citation does not.
    """
    rules = register["portfolio"]
    band = int(rules.get("sellWhenRankAbove") or 40)
    vetoed = _vetoed(theses) if apply_vetoes else set()
    buyable = _buyable_symbols(theses)
    covered = {str(thesis.get("symbol") or "") for thesis in theses if thesis.get("symbol")}
    ranked = sorted(
        (row for row in screen_rows if isinstance(row.get("rank"), int)),
        key=lambda row: (int(row["rank"]), str(row.get("symbol") or "")),
    )
    room = _sector_name_room(level, register)
    chosen: list[str] = []
    seen: set[str] = set()
    counts: dict[str, int] = {}

    def accept(row: dict[str, Any]) -> None:
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in seen or symbol in vetoed or len(chosen) >= int(rules["maxPositions"]):
            return
        sector = sectors.get(symbol) or str(row.get("sector") or "")
        if not sector or counts.get(sector, 0) + 1 > room + _DUST:
            return
        sectors[symbol] = sector
        chosen.append(symbol)
        seen.add(symbol)
        counts[sector] = counts.get(sector, 0) + 1

    for row in ranked:
        symbol = str(row.get("symbol") or "")
        held_name = symbol in held and float(held.get(symbol) or 0) > 0 and int(row["rank"]) <= band
        if held_name and (not require_thesis or symbol in covered):
            accept(row)
    for row in ranked:
        symbol = str(row.get("symbol") or "")
        if require_thesis:
            if symbol in buyable:
                accept(row)
        else:
            accept(row)
    return _equal_weights(chosen, level, register, sectors)


def _equal_weights(
    symbols: list[str], level: float, register: dict[str, Any], sectors: dict[str, str]
) -> dict[str, float]:
    rules = register["portfolio"]
    if not symbols:
        return {}
    exposure = max(0.0, float(level) - float(rules["cashBufferWeight"]))
    share = exposure / len(symbols)
    cap = float(rules["maxPositionWeightAtBuy"])
    weights = {symbol: min(share, cap) for symbol in symbols}
    _cap_sectors(weights, sectors, float(rules["maxSectorWeight"]) * float(level))
    return weights


def _sector_name_room(level: float, register: dict[str, Any]) -> float:
    """How many equal-weight names fit in one sector when the book is full.

    The 8 percent buy cap would allow only three. At twenty names the equal
    weight is about 4.9 percent, and five of those still fit under 25 percent.
    """
    rules = register["portfolio"]
    exposure = max(0.0, float(level) - float(rules["cashBufferWeight"]))
    positions = int(rules["maxPositions"])
    if exposure <= 0 or positions <= 0:
        return 0.0
    share = min(exposure / positions, float(rules["maxPositionWeightAtBuy"]))
    if share <= 0:
        return 0.0
    return float(rules["maxSectorWeight"]) * float(level) / share


def _buyable(thesis: dict[str, Any]) -> bool:
    """A new ranked name needs an active cited buy or hold, and not a pass."""
    if thesis.get("status") not in {None, "active"}:
        return False
    if thesis.get("positionEffect") == "pass":
        return False
    if str(thesis.get("decision") or "") not in {"buy", "hold"}:
        return False
    return _cited(thesis)


def _buyable_symbols(theses: list[dict[str, Any]]) -> set[str]:
    found: set[str] = set()
    for thesis in theses:
        symbol = str(thesis.get("symbol") or "")
        if symbol and _buyable(thesis):
            found.add(symbol)
    return found


def _vetoed(theses: list[dict[str, Any]]) -> set[str]:
    found: set[str] = set()
    for thesis in theses:
        symbol = str(thesis.get("symbol") or "")
        if not symbol:
            continue
        if thesis.get("status") == "exit" or (thesis.get("decision") == "avoid" and _cited(thesis)):
            found.add(symbol)
    return found


def _cited(thesis: dict[str, Any]) -> bool:
    citations = thesis.get("citations")
    return isinstance(citations, list) and any(str(item).strip() for item in citations)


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
