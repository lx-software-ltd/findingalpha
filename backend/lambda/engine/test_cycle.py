"""Holds, the daily check, the brief, and execution."""

from __future__ import annotations

import logging
import unittest
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import brief
import brief_email
import daily_check
import execution
import holds
import orders
from broker import FakeBroker
from memory_records import MemoryRecords

REGISTER = {
    "portfolio": {
        "maxPositionWeightHard": 0.10,
        "maxPositionWeightAtBuy": 0.08,
        "maxSectorWeight": 0.25,
        "cashBufferWeight": 0.02,
    },
    "execution": {
        "maxOrderWeight": 0.12,
        "maxOrdersPerDay": 40,
        "holdExpiresAfterSessions": 5,
        "maxPriceMoveSinceProposal": 0.10,
    },
    "leverage": {
        "hardCap": 1.5,
        "levels": [1.0, 1.25, 1.5],
        "stepUp": {"maxBenchmarkVolatility20": 0.15, "maxPortfolioDrawdown": 0.05},
        "stepDown": {"toOneAtPortfolioDrawdown": 0.10, "toOneAtBenchmarkVolatility20": 0.25},
        "trimWhenAboveLevelBy": 0.05,
        "haltBuysAtPortfolioDrawdown": 0.20,
    },
    "exits": {"reviewAtLossFromCost": 0.25, "maxSingleNameDebatesPerDay": 3},
}


def _quiet(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "records": MemoryRecords(),
        "register": REGISTER,
        "theses": [{"symbol": "AAA", "status": "active", "killCriteria": [{"id": "roicBelow", "threshold": 0.05}]}],
        "snapshots": {"AAA": {"roic": 0.2}},
        "positions": {"AAA": Decimal("1")},
        "prices": {"AAA": Decimal("10")},
        "equity": Decimal("1000"),
        "costs": {"AAA": Decimal("10")},
        "filings": {},
        "news": {},
        "universe": {"AAA"},
        "market": {"last": 120.0, "sma50": 110.0, "sma200": 100.0, "volatility20": 0.1},
        "equity_series": [1000.0, 1000.0],
        "current_level": 1.0,
        "leverage_enabled": True,
        "committee_enabled": False,
        "reconcile_clean": True,
    }
    base.update(overrides)
    return base


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class CycleTest(unittest.TestCase):
    def test_the_next_session_skips_the_weekend_and_a_holiday(self) -> None:
        friday = date(2026, 12, 4)
        self.assertEqual(holds.next_session(friday, set()), date(2026, 12, 7))
        self.assertEqual(holds.next_session(friday, {date(2026, 12, 7)}), date(2026, 12, 8))

    def test_veto_is_idempotent_and_loses_once_execution_starts(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"}],
            {"AAA": "thesis-1"},
            "hash",
            "risk_trim",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        created = holds.create_for_batch("batch-1", records, today=date(2026, 12, 4))
        hold_id = created[0]["holdId"]
        first = holds.veto(hold_id, "owner", "do not sell", records, "2026-12-04T10:00:00Z")
        second = holds.veto(hold_id, "owner", "do not sell", records, "2026-12-04T10:01:00Z")
        self.assertEqual(second["status"], "vetoed")
        self.assertEqual(second["vetoedAt"], first["vetoedAt"])
        row = records.get(orders.PK, f"HOLD#{hold_id}")
        assert row is not None
        row["status"] = "executing"
        records.put(row)
        with self.assertRaises(holds.HoldError) as raised:
            holds.veto(hold_id, "owner", "again", records, "2026-12-04T10:02:00Z")
        self.assertEqual(raised.exception.status, 409)

    def test_a_hold_expires_after_five_sessions(self) -> None:
        records = MemoryRecords()
        records.put(
            {
                "pk": orders.PK,
                "sk": "HOLD#old",
                "holdId": "old",
                "status": "pending",
                "executeAt": "2026-12-01T09:45:00-05:00",
            }
        )
        expired = holds.expire_old(date(2026, 12, 10), records, 5)
        self.assertEqual(expired, ["old"])

    def test_each_rule_and_a_quiet_day(self) -> None:
        quiet = daily_check.run("2026-12-04", **_quiet())  # type: ignore[arg-type]
        self.assertEqual(quiet["intents"], [])
        killed = daily_check.run("2026-12-04", **_quiet(snapshots={"AAA": {"roic": 0.01}}))  # type: ignore[arg-type]
        self.assertEqual(killed["intents"][0]["reason"], "thesis_exit")
        heavy = daily_check.run(
            "2026-12-04",
            **_quiet(positions={"AAA": Decimal("20")}, prices={"AAA": Decimal("10")}, equity=Decimal("100")),  # type: ignore[arg-type]
        )
        self.assertEqual(heavy["intents"][0]["reason"], "risk_trim")

    def test_an_unclean_reconcile_skips_the_check(self) -> None:
        result = daily_check.run("2026-12-04", **_quiet(reconcile_clean=False))  # type: ignore[arg-type]
        self.assertEqual(result["status"], "skipped_reconcile")

    def test_a_broken_triage_without_an_avoid_sells_nothing(self) -> None:
        result = daily_check.run(
            "2026-12-04",
            **_quiet(  # type: ignore[arg-type]
                committee_enabled=True,
                filings={"AAA": 1},
                triage=lambda _thesis: {"assessment": "broken"},
                debate=lambda _symbol: {"decision": "hold"},
            ),
        )
        self.assertEqual(result["intents"], [])

    def test_merged_sales_never_exceed_the_holding(self) -> None:
        merged = daily_check._merge(
            [
                {"symbol": "AAA", "side": "sell", "quantity": Decimal("5"), "reason": "thesis_exit"},
                {"symbol": "AAA", "side": "sell", "quantity": Decimal("9"), "reason": "risk_trim"},
            ],
            {"AAA": Decimal("4")},
        )
        self.assertEqual(merged[0]["quantity"], 4)

    def test_the_brief_escapes_markup_and_sends_once(self) -> None:
        document = brief.compile(
            "2026-12-04",
            "daily",
            {"planned": [{"symbol": "AAA", "side": "buy", "reason": "rebalance", "thesis": "<script> &"}]},
        )
        self.assertIn("1 order planned", brief.subject(document))
        rendered = brief.render_html(document)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("&amp;", rendered)
        records = MemoryRecords()
        sent: list[str] = []
        handler = _Capture()
        logging.getLogger("brief_email").addHandler(handler)

        def _once(**_kwargs: object) -> str:
            sent.append("once")
            return "msg-1"

        def _twice(**_kwargs: object) -> str:
            sent.append("twice")
            return "msg-2"

        try:
            first = brief_email.send(
                document,
                records,
                _once,
                enabled=True,
                recipient="owner@example.com",
                from_address="desk@example.com",
                now="2026-12-04T05:30:00Z",
            )
            second = brief_email.send(
                document,
                records,
                _twice,
                enabled=True,
                recipient="owner@example.com",
                from_address="desk@example.com",
                now="2026-12-04T05:31:00Z",
            )
        finally:
            logging.getLogger("brief_email").removeHandler(handler)
        self.assertTrue(first["sent"])
        self.assertEqual(second["reason"], "already")
        self.assertEqual(sent, ["once"])
        dumped = " ".join(record.getMessage() for record in handler.records)
        self.assertNotIn("owner@example.com", dumped)

    def test_a_quiet_brief_says_there_is_no_action(self) -> None:
        document = brief.compile("2026-12-04", "daily", {})
        self.assertEqual(brief.subject(document), "[Finding Alpha] Daily brief 2026-12-04: no action")

    def test_execution_defers_on_a_holiday_and_blocks_when_the_switch_is_off(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"}],
            {"AAA": "thesis-1"},
            "hash",
            "risk_trim",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        holds.create_for_batch("batch-1", records, today=date(2026, 12, 3))
        broker = FakeBroker()
        broker.clock_row = {"is_open": False}
        execution.execute_holds(
            broker=broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            now="2026-12-07T14:45:00Z",
            today=date(2026, 12, 7),
            newest_price_date="2026-12-04",
            previous_session="2026-12-04",
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        self.assertEqual(broker.submitted, [])
        broker.clock_row = {"is_open": True}
        execution.execute_holds(
            broker=broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0},
            now="2099-01-01T00:00:00Z",
            today=date(2026, 12, 8),
            newest_price_date="2026-12-04",
            previous_session="2026-12-04",
            trading_enabled=False,
            blockers=lambda _side: [],
        )
        self.assertEqual(broker.submitted, [])

    def test_buys_wait_for_sells_and_a_second_execute_submits_once(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [
                {"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"},
                {"symbol": "BBB", "side": "buy", "quantity": 1, "reason": "rebalance"},
            ],
            {"AAA": "thesis-1", "BBB": "thesis-2"},
            "hash",
            "rebalance",
            {"AAA": 10.0, "BBB": 10.0},
            records=records,
            batch_id="batch-1",
        )
        holds.create_for_batch("batch-1", records, today=date(2026, 12, 3))
        broker = FakeBroker()
        broker.account_row = {"equity": "1000", "cash": "1000"}
        broker.position_rows = [{"symbol": "AAA", "qty": "1", "side": "long"}]
        kwargs: dict[str, Any] = dict(
            broker=broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0, "BBB": 10.0},
            now="2099-01-01T00:00:00Z",
            today=date(2026, 12, 8),
            newest_price_date="2026-12-07",
            previous_session="2026-12-04",
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        execution.execute_holds(**kwargs)
        self.assertEqual([item["side"] for item in broker.submitted], ["sell"])
        execution.execute_holds(**kwargs)
        self.assertEqual(len(broker.submitted), 1)
        waiting = orders.continue_batch(
            "batch-1", broker, **{key: value for key, value in kwargs.items() if key != "broker"}
        )
        self.assertTrue(waiting["waiting"])
        for order in records.query_pk(orders.PK, "ORDER#"):
            if order["side"] == "sell":
                order["status"] = "filled"
                records.put(order)
        done = orders.continue_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0, "BBB": 10.0},
            universe={"AAA", "BBB"},
            sectors={"AAA": "book", "BBB": "book"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        self.assertEqual(len(done["submitted"]), 1)

    def test_a_buy_waits_until_the_hold_time(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [{"symbol": "BBB", "side": "buy", "quantity": 1, "reason": "rebalance"}],
            {"BBB": "thesis-2"},
            "hash",
            "rebalance",
            {"BBB": 10.0},
            records=records,
            batch_id="batch-1",
        )
        holds.create_for_batch("batch-1", records, today=date(2026, 12, 4))
        broker = FakeBroker()
        broker.account_row = {"equity": "1000", "cash": "1000"}
        broker.clock_row = {"is_open": True}
        kwargs: dict[str, Any] = dict(
            broker=broker,
            records=records,
            register=REGISTER,
            prices={"BBB": 10.0},
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        with patch("cycle_data.sectors", return_value={"BBB": "tech"}):
            early = execution.continue_open(**kwargs, now="2026-12-07T14:31:00+00:00")
            self.assertEqual(early["submitted"], [])
            self.assertEqual(broker.submitted, [])
            later = execution.continue_open(**kwargs, now="2026-12-07T14:46:00+00:00")
        self.assertEqual(len(later["submitted"]), 1)
        self.assertEqual(len(broker.submitted), 1)

    def test_a_buy_that_moved_too_far_is_blocked(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [{"symbol": "BBB", "side": "buy", "quantity": 1, "reason": "rebalance"}],
            {"BBB": "thesis-2"},
            "hash",
            "rebalance",
            {"BBB": 10.0},
            records=records,
            batch_id="batch-1",
        )
        holds.create_for_batch("batch-1", records, today=date(2026, 12, 3))
        execution._move_price(records, "batch-1", {"BBB": 12.0}, REGISTER)
        self.assertEqual(records.query_pk(orders.PK, "ORDER#")[0]["status"], "blocked")

    def test_a_hold_is_not_due_at_ten_utc(self) -> None:
        records = MemoryRecords()
        records.put(
            {
                "pk": orders.PK,
                "sk": "HOLD#early",
                "holdId": "early",
                "batchId": "batch-1",
                "status": "pending",
                "executeAt": "2026-12-04T09:45:00-05:00",
            }
        )
        self.assertEqual(holds.due("2026-12-04T10:00:00Z", records), {})
        self.assertIn("batch-1", holds.due("2026-12-04T14:45:00Z", records))

    def test_a_closed_summer_market_keeps_the_daylight_offset(self) -> None:
        records = MemoryRecords()
        records.put(
            {
                "pk": orders.PK,
                "sk": "HOLD#summer",
                "holdId": "summer",
                "status": "pending",
                "executeAt": "2026-07-02T09:45:00-04:00",
            }
        )
        execution._defer(records, date(2026, 7, 2), set())
        summer = records.get(orders.PK, "HOLD#summer")
        assert summer is not None
        self.assertEqual(summer["executeAt"], "2026-07-03T09:45:00-04:00")

    def test_an_expired_hold_expires_its_order(self) -> None:
        records = MemoryRecords()
        written = orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"}],
            {"AAA": "thesis-1"},
            "hash",
            "risk_trim",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        orders.transition(written[0]["orderId"], "proposed", "held", records)
        records.put(
            {
                "pk": orders.PK,
                "sk": "HOLD#old",
                "holdId": "old",
                "orderId": written[0]["orderId"],
                "status": "pending",
                "executeAt": "2026-12-01T09:45:00-05:00",
            }
        )
        holds.expire_old(date(2026, 12, 10), records, 5)
        expired = records.get(orders.PK, f"ORDER#{written[0]['orderId']}")
        assert expired is not None
        self.assertEqual(expired["status"], "expired")

    def test_a_veto_loses_when_the_order_was_already_sent(self) -> None:
        records = MemoryRecords()
        written = orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"}],
            {"AAA": "thesis-1"},
            "hash",
            "risk_trim",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        created = holds.create_for_batch("batch-1", records, today=date(2026, 12, 4))
        orders.transition(written[0]["orderId"], "held", "submitted", records)
        with self.assertRaises(holds.HoldError) as raised:
            holds.veto(created[0]["holdId"], "owner", "too late", records, "2026-12-04T15:00:00Z")
        self.assertEqual(raised.exception.status, 409)
        pending = records.get(orders.PK, f"HOLD#{created[0]['holdId']}")
        assert pending is not None
        self.assertEqual(pending["status"], "pending")

    def test_an_open_broker_order_stays_submitted(self) -> None:
        records = MemoryRecords()
        written = orders.propose(
            [{"symbol": "AAA", "side": "buy", "quantity": 1}],
            {"AAA": "thesis-1"},
            "hash",
            "rebalance",
            {"AAA": 10.0},
            records=records,
            batch_id="batch-1",
        )
        orders.transition(written[0]["orderId"], "proposed", "held", records)
        orders.transition(written[0]["orderId"], "held", "submitted", records)
        broker = FakeBroker()
        broker.orders = [{"client_order_id": written[0]["orderId"], "status": "accepted"}]
        execution.post_trade(broker, records, "2026-12-04T21:30:00Z")
        stored = records.get(orders.PK, f"ORDER#{written[0]['orderId']}")
        assert stored is not None
        self.assertEqual(stored["status"], "submitted")

    def test_a_partial_sell_releases_the_buy(self) -> None:
        records = MemoryRecords()
        orders.propose(
            [
                {"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "risk_trim"},
                {"symbol": "BBB", "side": "buy", "quantity": 1, "reason": "rebalance"},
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
                orders.transition(order["orderId"], "submitted", "partially_filled", records)
        broker = FakeBroker()
        done = orders.continue_batch(
            "batch-1",
            broker,
            records=records,
            register=REGISTER,
            prices={"AAA": 10.0, "BBB": 10.0},
            universe={"AAA", "BBB"},
            sectors={"AAA": "book", "BBB": "book"},
            target_level=1.0,
            trading_enabled=True,
            blockers=lambda _side: [],
        )
        self.assertEqual(len(done["submitted"]), 1)


if __name__ == "__main__":
    unittest.main()
