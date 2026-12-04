"""Order transitions and the batch gate."""

from __future__ import annotations

import unittest
from typing import Any

import orders
from broker import FakeBroker
from memory_records import MemoryRecords
from store import ConditionNotMet

REGISTER = {
    "portfolio": {"maxPositionWeightHard": 0.10, "maxSectorWeight": 0.25},
    "execution": {"maxOrderWeight": 0.12, "maxOrdersPerDay": 40},
    "leverage": {"hardCap": 1.5},
}


def _propose(records: MemoryRecords, side: str = "buy", symbol: str = "AAA", quantity: int = 1) -> str:
    written = orders.propose(
        [{"symbol": symbol, "side": side, "quantity": quantity}],
        {symbol: "thesis-1"},
        "hash",
        "rebalance",
        {symbol: 10.0},
        records=records,
        batch_id="batch-1",
    )
    orders.transition(written[0]["orderId"], "proposed", "held", records)
    return written[0]["orderId"]


class OrdersTest(unittest.TestCase):
    def test_an_illegal_transition_fails(self) -> None:
        records = MemoryRecords()
        order_id = _propose(records)
        with self.assertRaises(orders.OrderError):
            orders.transition(order_id, "proposed", "filled", records)

    def test_a_blocked_batch_submits_nothing(self) -> None:
        records = MemoryRecords()
        _propose(records, quantity=100)
        broker = FakeBroker()
        result = orders.submit_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        self.assertEqual(result["submitted"], [])
        self.assertEqual(broker.submitted, [])
        self.assertEqual(records.query_pk(orders.PK, "ORDER#")[0]["status"], "blocked")

    def test_the_switch_off_submits_nothing(self) -> None:
        records = MemoryRecords()
        _propose(records)
        broker = FakeBroker()
        result = orders.submit_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech"},
            target_level=1.0,
            trading_enabled=False,
            blockers=lambda _side: [],
        )
        self.assertEqual(result["submitted"], [])
        self.assertEqual(broker.submitted, [])
        self.assertEqual(records.query_pk(orders.PK, "ORDER#")[0]["status"], "held")

    def test_a_second_submit_sends_nothing_new(self) -> None:
        records = MemoryRecords()
        _propose(records)
        broker = FakeBroker()
        kwargs: dict[str, Any] = dict(
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        first = orders.submit_batch("batch-1", broker, **kwargs)
        second = orders.submit_batch("batch-1", broker, **kwargs)
        self.assertEqual(len(first["submitted"]), 1)
        self.assertEqual(second["submitted"], [])
        self.assertEqual(len(broker.submitted), 1)

    def test_two_workers_cannot_both_move_an_order(self) -> None:
        records = MemoryRecords()
        order_id = _propose(records)
        orders.transition(order_id, "held", "submitted", records)
        with self.assertRaises(ConditionNotMet):
            orders.transition(order_id, "held", "submitted", records)

    def test_a_broker_rejection_is_stored(self) -> None:
        records = MemoryRecords()
        _propose(records)
        broker = FakeBroker()
        broker.reject_reason = "rejected by the venue"
        orders.submit_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        row = records.query_pk(orders.PK, "ORDER#")[0]
        self.assertEqual(row["status"], "rejected")
        self.assertIn("venue", row["brokerReason"])

    def test_an_exit_without_a_thesis_is_submitted(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "thesis_exit"}],
            {},
            "hash",
            "thesis_exit",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        order_id = records.query_pk(orders.PK, "ORDER#")[0]["orderId"]
        orders.transition(order_id, "proposed", "held", records)
        broker = FakeBroker()
        broker.position_rows = [{"symbol": "AAA", "qty": "1", "side": "long"}]
        result = orders.submit_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        self.assertEqual(result["submitted"], [order_id])

    def test_a_gap_up_shrinks_the_rotation_buys_to_the_filled_sale(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [
                {"symbol": "AAA", "side": "sell", "quantity": 10, "reason": "rebalance"},
                {"symbol": "BBB", "side": "buy", "quantity": 10, "reason": "rebalance"},
            ],
            {"AAA": "thesis-1", "BBB": "thesis-2"},
            "hash",
            "rebalance",
            {"AAA": 10.0, "BBB": 10.0},
            records=records,
            batch_id="batch-1",
        )
        for order in records.query_pk(orders.PK, "ORDER#"):
            orders.transition(order["orderId"], "proposed", "held", records)
            if order["side"] == "sell":
                orders.transition(order["orderId"], "held", "submitted", records)
                orders.transition(
                    order["orderId"],
                    "submitted",
                    "partially_filled",
                    records,
                    filledQty=4,
                    filledAvgPrice=10,
                )
        broker = FakeBroker()
        broker.account_row = {"equity": "1000", "cash": "1000"}
        register = {**REGISTER, "leverage": {**REGISTER["leverage"], "haltBuysFundsRotation": True}}
        result = orders.continue_batch(
            "batch-1",
            broker,
            records=records,
            register=register,
            prices={"AAA": 10.0, "BBB": 20.0},
            universe={"AAA", "BBB"},
            sectors={"AAA": "tech", "BBB": "health"},
            target_level=1.0,
            trading_enabled=True,
            buys_halted=True,
            blockers=lambda _side: ["drawdown_halt"],
        )
        stored = {item["symbol"]: item for item in records.query_pk(orders.PK, "ORDER#")}
        self.assertEqual(stored["BBB"]["quantity"], 2)
        self.assertEqual(result["submitted"], [stored["BBB"]["orderId"]])


if __name__ == "__main__":
    unittest.main()
