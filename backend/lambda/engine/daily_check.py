"""Rules that run after a clean reconcile. The first five do not call a model."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import leverage
import orders

_CONTRACT = {
    "roicBelow": ("roic", "<"),
    "netDebtToEbitdaAbove": ("netDebtToEbitda", ">"),
    "fcfMarginBelow": ("fcfMargin", "<"),
    "compositeRankAbove": ("compositeRank", ">"),
}


def run(
    date: str,
    *,
    records: Any,
    register: dict[str, Any],
    theses: list[dict[str, Any]],
    snapshots: dict[str, dict[str, Any]],
    positions: dict[str, Decimal],
    prices: dict[str, Decimal],
    equity: Decimal,
    costs: dict[str, Decimal],
    filings: dict[str, int],
    news: dict[str, int],
    universe: set[str],
    market: dict[str, float] | None,
    equity_series: list[float],
    current_level: float,
    leverage_enabled: bool,
    committee_enabled: bool,
    triage: Any = None,
    debate: Any = None,
    reconcile_clean: bool = True,
) -> dict[str, Any]:
    """Sell intents only. A quiet day proposes nothing."""
    if not reconcile_clean:
        return {"ok": True, "status": "skipped_reconcile", "intents": []}
    intents: list[dict[str, Any]] = []
    broken: list[str] = []
    watch: list[str] = []
    for thesis in theses:
        if thesis.get("status") not in {None, "active"}:
            continue
        symbol = str(thesis["symbol"])
        hit = _kill(thesis, snapshots.get(symbol, {}))
        if hit is not None and symbol in positions:
            thesis["status"] = "broken"
            broken.append(symbol)
            intents.append(_sell(symbol, positions[symbol], "thesis_exit"))
    for symbol, quantity in positions.items():
        price = prices.get(symbol)
        if price is None or equity <= 0:
            watch.append(symbol)
            continue
        weight = quantity * price / equity
        if weight > Decimal(str(register["portfolio"]["maxPositionWeightHard"])):
            target = Decimal(str(register["portfolio"]["maxPositionWeightAtBuy"])) * equity / price
            intents.append(_sell(symbol, quantity - target, "risk_trim"))
        cost = costs.get(symbol)
        if cost and price <= cost * (1 - Decimal(str(register["exits"]["reviewAtLossFromCost"]))):
            watch.append(symbol)
        if filings.get(symbol):
            watch.append(symbol)
        if symbol not in universe:
            watch.append(symbol)
    level = leverage.target_level(
        current_level,
        market,
        leverage.drawdown(equity_series),
        register,
        leverage_enabled,
        False,
    )
    intents.extend(_leverage_sales(register, positions, prices, equity, level, current_level))
    halted = leverage.buys_halted(leverage.drawdown(equity_series), register)
    if halted:
        import breakers

        breakers.trip("drawdown_halt", "portfolio drawdown", {"date": date}, records, date)
    if committee_enabled and triage is not None:
        intents.extend(_events(theses, filings, news, positions, register, triage, debate, watch, broken))
    merged = _merge(intents, positions)
    if merged:
        orders.propose(
            merged,
            _thesis_ids(merged, theses),
            _register_hash(theses, register),
            "risk_trim",
            _float_prices(prices),
            records=records,
            batch_id=f"daily-{date}",
        )
    import cycle_load

    cycle_load.remember_level(records, level, leverage_enabled)
    return {"ok": True, "status": "succeeded", "intents": merged, "watch": watch, "level": level, "buysHalted": halted}


def _thesis_ids(intents: list[dict[str, Any]], theses: list[dict[str, Any]]) -> dict[str, str]:
    by_symbol = {str(item.get("symbol") or ""): item for item in theses}
    found: dict[str, str] = {}
    for item in intents:
        symbol = str(item["symbol"])
        thesis = by_symbol.get(symbol) or {}
        version = thesis.get("sk") or thesis.get("createdAt") or "active"
        found[symbol] = f"{symbol}/{version}"
    return found


def _register_hash(theses: list[dict[str, Any]], register: dict[str, Any]) -> str:
    for thesis in theses:
        digest = str(thesis.get("registerHash") or "")
        if digest and digest != "hash":
            return digest
    import methodology

    return methodology.scoring_hash(register)


def _kill(thesis: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any] | None:
    for item in thesis.get("killCriteria") or []:
        rule = _CONTRACT.get(str(item.get("id")))
        if rule is None or item.get("threshold") is None:
            continue
        field, op = rule
        value = snapshot.get(field)
        if value is None:
            continue
        if op == "<" and float(value) < float(item["threshold"]):
            return item
        if op == ">" and float(value) > float(item["threshold"]):
            return item
    return None


def _leverage_sales(
    register: dict[str, Any],
    positions: dict[str, Decimal],
    prices: dict[str, Decimal],
    equity: Decimal,
    level: float,
    current: float,
) -> list[dict[str, Any]]:
    if equity <= 0 or not positions:
        return []
    gross = sum(quantity * prices.get(symbol, Decimal("0")) for symbol, quantity in positions.items())
    exposure = gross / equity
    target = Decimal(str(level)) - Decimal(str(register["portfolio"]["cashBufferWeight"]))
    dropped = Decimal(str(level)) == 1 and Decimal(str(current)) > 1
    trim = exposure > Decimal(str(level)) + Decimal(str(register["leverage"]["trimWhenAboveLevelBy"]))
    if not dropped and not trim:
        return []
    if exposure <= target or exposure <= 0:
        return []
    keep = target / exposure
    reason = "leverage_step_down" if dropped else "risk_trim"
    return [_sell(symbol, quantity * (1 - keep), reason) for symbol, quantity in positions.items()]


def _events(
    theses: list[dict[str, Any]],
    filings: dict[str, int],
    news: dict[str, int],
    positions: dict[str, Decimal],
    register: dict[str, Any],
    triage: Any,
    debate: Any,
    watch: list[str],
    broken: list[str],
) -> list[dict[str, Any]]:
    intents: list[dict[str, Any]] = []
    debates = 0
    limit = int(register["exits"]["maxSingleNameDebatesPerDay"])
    for thesis in theses:
        symbol = str(thesis["symbol"])
        # Headlines for the shortlist are stored for the monthly committee.
        # A name we do not hold does not get a model call.
        if symbol not in positions:
            continue
        if not filings.get(symbol) and news.get(symbol, 0) < 5:
            continue
        result = triage(thesis)
        assessment = str(result.get("assessment") or "")
        if assessment == "weakened":
            watch.append(symbol)
        if assessment != "broken" or debate is None or debates >= limit:
            continue
        debates += 1
        chair = debate(symbol)
        if chair.get("decision") == "avoid" and symbol in positions:
            thesis["status"] = "exit"
            broken.append(symbol)
            intents.append(_sell(symbol, positions[symbol], "thesis_exit"))
    return intents


def _merge(intents: list[dict[str, Any]], positions: dict[str, Decimal]) -> list[dict[str, Any]]:
    largest: dict[str, dict[str, Any]] = {}
    for intent in intents:
        symbol = intent["symbol"]
        current = largest.get(symbol)
        if current is None or intent["quantity"] > current["quantity"]:
            largest[symbol] = intent
    merged = []
    for symbol, intent in largest.items():
        held = positions.get(symbol, Decimal("0"))
        quantity = min(Decimal(str(intent["quantity"])), held)
        if quantity > 0:
            merged.append({**intent, "quantity": int(quantity)})
    return merged


def _sell(symbol: str, quantity: Decimal, reason: str) -> dict[str, Any]:
    return {"symbol": symbol, "side": "sell", "quantity": quantity, "reason": reason}


def _float_prices(prices: dict[str, Decimal]) -> dict[str, float]:
    return {symbol: float(value) for symbol, value in prices.items()}
