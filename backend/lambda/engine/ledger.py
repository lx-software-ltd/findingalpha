"""The paper ledger. Capital enters only through the broker's opening equity."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

PK = "PORTFOLIO#paper"


def open_account(account: dict[str, Any], records: Any, now: str) -> dict[str, Any]:
    """One opening balance, equal to the broker's equity. A second call changes nothing."""
    existing = _of_type(records, "opening_balance")
    if existing:
        return existing[0]
    return _put(
        records,
        entry_id=f"open-{now}",
        ts=now,
        entry_type="opening_balance",
        amount=_decimal(account["equity"]),
        synthetic=False,
        source="broker",
    )


def book_fills(activities: list[dict[str, Any]], records: Any) -> list[dict[str, Any]]:
    """One row per FILL. The same activity id is a no-op."""
    posted: list[dict[str, Any]] = []
    for activity in activities:
        if activity.get("activity_type") != "FILL":
            continue
        entry_id = str(activity["id"])
        if records.get(PK, f"LEDGER#{entry_id}"):
            continue
        quantity = _decimal(activity["qty"])
        price = _decimal(activity["price"])
        side = str(activity["side"])
        signed = -(quantity * price) if side == "buy" else quantity * price
        posted.append(
            _put(
                records,
                entry_id=entry_id,
                ts=str(activity.get("transaction_time") or ""),
                entry_type="buy" if side == "buy" else "sell",
                symbol=str(activity.get("symbol") or ""),
                quantity=quantity,
                price=price,
                amount=signed,
                synthetic=False,
                source="broker",
                order_id=str(activity.get("order_id") or ""),
            )
        )
    return posted


def book_dividends(
    date: str,
    holdings: dict[str, Any],
    dividends: list[dict[str, Any]],
    register: dict[str, Any],
    records: Any,
    *,
    dividends_synthetic: bool = True,
) -> None:
    """Cash dividend and withholding. Withholding stays synthetic on paper."""
    rate = _decimal(register["tax"]["dividendWithholdingRate"])
    for dividend in dividends:
        symbol = str(dividend["symbol"])
        quantity = _decimal(holdings.get(symbol, 0))
        if quantity <= 0:
            continue
        gross = quantity * _decimal(dividend["cashPerShare"])
        _put(
            records,
            entry_id=f"div-{date}-{symbol}",
            ts=date,
            entry_type="dividend",
            symbol=symbol,
            quantity=quantity,
            amount=gross,
            synthetic=dividends_synthetic,
            source="register" if dividends_synthetic else "broker",
        )
        _put(
            records,
            entry_id=f"divwh-{date}-{symbol}",
            ts=date,
            entry_type="dividend_withholding",
            symbol=symbol,
            quantity=quantity,
            amount=-(gross * rate),
            synthetic=True,
            source="register",
        )


def book_interest(
    date: str, settlement_debit: Any, register: dict[str, Any], records: Any, *, synthetic: bool = True
) -> None:
    """One calendar day. The base is the settlement-date debit, and a zero debit is a zero charge."""
    if records.get(PK, f"LEDGER#int-{date}"):
        return
    debit = max(Decimal("0"), _decimal(settlement_debit))
    charge = debit * _decimal(register["leverage"]["marginRateAnnual"]) / Decimal("360")
    _put(
        records,
        entry_id=f"int-{date}",
        ts=date,
        entry_type="margin_interest",
        amount=-charge,
        synthetic=synthetic,
        source="register" if synthetic else "broker",
    )


def book_running_cost(month: str, total_usd: Any, records: Any, now: str) -> None:
    """The month's spend. Synthetic, so it never enters broker cash."""
    if records.get(PK, f"LEDGER#cost-{month}"):
        return
    _put(
        records,
        entry_id=f"cost-{month}",
        ts=now,
        entry_type="running_cost",
        amount=-_decimal(total_usd),
        synthetic=True,
        source="costs",
    )


def positions_before(records: Any, day: str) -> dict[str, Decimal]:
    """Share counts from fills booked strictly before ``day``. That is the previous close."""
    held: dict[str, Decimal] = {}
    for entry in _entries(records):
        if entry["type"] not in {"buy", "sell"}:
            continue
        if str(entry.get("ts") or "")[:10] >= day:
            continue
        sign = Decimal("1") if entry["type"] == "buy" else Decimal("-1")
        symbol = str(entry.get("symbol") or "")
        held[symbol] = held.get(symbol, Decimal("0")) + sign * _decimal(entry.get("quantity"))
    return {symbol: quantity for symbol, quantity in held.items() if quantity != 0}


def activity_since(records: Any) -> str:
    """The broker ``after`` cursor. Fills already booked are ignored on the next read."""
    snaps = records.query_pk(PK, "SNAP#")
    if snaps:
        return f"{str(snaps[-1].get('date') or '')[:10]}T00:00:00Z"
    return "1970-01-01T00:00:00Z"


def positions(records: Any) -> dict[str, Decimal]:
    held: dict[str, Decimal] = {}
    for entry in _entries(records):
        if entry["type"] not in {"buy", "sell"}:
            continue
        sign = Decimal("1") if entry["type"] == "buy" else Decimal("-1")
        symbol = str(entry.get("symbol") or "")
        held[symbol] = held.get(symbol, Decimal("0")) + sign * _decimal(entry.get("quantity"))
    return {symbol: quantity for symbol, quantity in held.items() if quantity != 0}


def cash_real(records: Any) -> Decimal:
    return _cash(records, synthetic=False)


def cash_synthetic(records: Any) -> Decimal:
    return _cash(records, synthetic=True)


def equity(prices: dict[str, Any], records: Any) -> Decimal:
    value = cash_real(records) + cash_synthetic(records)
    for symbol, quantity in positions(records).items():
        value += quantity * _decimal(prices.get(symbol, 0))
    return value


def snapshot(date: str, records: Any, body: dict[str, Any]) -> dict[str, Any]:
    item = {"pk": PK, "sk": f"SNAP#{date}", "date": date, **body}
    records.put(item)
    return item


def _cash(records: Any, *, synthetic: bool) -> Decimal:
    total = Decimal("0")
    for entry in _entries(records):
        if bool(entry.get("synthetic")) is synthetic:
            total += _decimal(entry.get("amountUsd"))
    return total


def _of_type(records: Any, entry_type: str) -> list[dict[str, Any]]:
    return [entry for entry in _entries(records) if entry.get("type") == entry_type]


def _entries(records: Any) -> list[dict[str, Any]]:
    return records.query_pk(PK, "LEDGER#")


def _put(records: Any, **fields: Any) -> dict[str, Any]:
    item = {
        "pk": PK,
        "sk": f"LEDGER#{fields['entry_id']}",
        "id": fields["entry_id"],
        "ts": fields.get("ts", ""),
        "type": fields["entry_type"],
        "symbol": fields.get("symbol", ""),
        "quantity": str(fields.get("quantity", Decimal("0"))),
        "price": str(fields.get("price", Decimal("0"))),
        "amountUsd": str(fields.get("amount", Decimal("0"))),
        "synthetic": bool(fields.get("synthetic")),
        "source": fields.get("source", ""),
        "orderId": fields.get("order_id", ""),
        "note": fields.get("note", ""),
    }
    records.put(item)
    return item


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value or "0"))
