"""The rebalance stages after the committee: level, target, orders, holds, and the brief."""

from __future__ import annotations

import os
import unittest
from datetime import date
from typing import Any
from unittest.mock import patch

import breakers
import holds
import ledger
import orders
import rebalance_chain
from memory_records import MemoryRecords

REGISTER: dict[str, Any] = {
    "portfolio": {
        "minPositions": 12,
        "maxPositions": 20,
        "minConvictionToBuy": 3,
        "convictionMultipliers": {"3": 0.75, "4": 1.0, "5": 1.25},
        "maxPositionWeightAtBuy": 0.08,
        "maxPositionWeightHard": 0.10,
        "maxSectorWeight": 0.25,
        "cashBufferWeight": 0.02,
        "minTradeWeight": 0.01,
        "maxMonthlyTurnover": 0.25,
    },
    "leverage": {
        "hardCap": 1.5,
        "levels": [1.0, 1.25, 1.5],
        "stepUp": {"maxBenchmarkVolatility20": 0.15, "maxPortfolioDrawdown": 0.05},
        "stepDown": {"toOneAtPortfolioDrawdown": 0.10, "toOneAtBenchmarkVolatility20": 0.25},
        "trimWhenAboveLevelBy": 0.05,
        "haltBuysAtPortfolioDrawdown": 0.20,
    },
}
THESES = [
    {
        "symbol": "AAA",
        "sk": "V#1",
        "decision": "buy",
        "conviction": 5,
        "status": "active",
        "positionEffect": "open",
        "thesis": "Durable pricing power. Low debt. Third sentence.",
    },
    {"symbol": "BBB", "sk": "V#2", "decision": "buy", "conviction": 4, "status": "active", "positionEffect": "open"},
    {"symbol": "CCC", "sk": "V#3", "decision": "hold", "conviction": 5, "status": "active", "positionEffect": "pass"},
]
ROWS = [
    {"symbol": "AAA", "composite": 2.0, "sector": "tech"},
    {"symbol": "BBB", "composite": 1.0, "sector": "health"},
    {"symbol": "CCC", "composite": 3.0, "sector": "energy"},
]
CLOSES = {"AAA": 100.0, "BBB": 40.0, "CCC": 10.0, "DDD": 50.0}
FRIDAY = date(2026, 12, 4)


def _book() -> MemoryRecords:
    records = MemoryRecords()
    ledger.open_account({"equity": "10000"}, records, "2026-12-01T00:00:00Z")
    ledger.book_fills(
        [{"activity_type": "FILL", "id": "f1", "qty": "10", "price": "50", "side": "buy", "symbol": "DDD"}], records
    )
    return records


def _propose(records: MemoryRecords, **overrides: Any) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "records": records,
        "register": REGISTER,
        "today": FRIDAY,
        "now": "2026-12-05T00:30:00Z",
        "trading_enabled": True,
        "leverage_enabled": False,
        "theses": THESES,
        "screen_rows": ROWS,
        "closes": CLOSES,
        "counts": {"buy": 2, "hold": 1, "avoid": 0},
    }
    kwargs.update(overrides)
    return rebalance_chain.propose("2026-12-05T00-00-00.000Z", **kwargs)


def _orders(records: MemoryRecords) -> list[dict[str, Any]]:
    return records.query_pk(orders.PK, "ORDER#")


class RebalanceChainTest(unittest.TestCase):
    def test_trading_off_proposes_nothing_and_says_so_in_the_brief(self) -> None:
        records = _book()
        result = _propose(records, trading_enabled=False)
        self.assertEqual(result["status"], "skipped_disabled")
        self.assertEqual(_orders(records), [])
        document = records.get("BRIEF#2026-12-04", "REBALANCE")
        assert document is not None
        texts = [item["text"] for item in document["rebalance"]]
        self.assertIn("Trading is off. No orders were proposed.", texts)

    def test_an_unopened_book_proposes_nothing(self) -> None:
        result = _propose(MemoryRecords())
        self.assertEqual(result["status"], "skipped_no_book")

    def test_the_target_becomes_held_orders_for_the_next_session(self) -> None:
        records = _book()
        result = _propose(records)
        self.assertEqual(result["status"], "proposed")
        placed = {(item["symbol"], item["side"]): item for item in _orders(records)}
        self.assertEqual(set(placed), {("DDD", "sell"), ("AAA", "buy"), ("BBB", "buy")})
        self.assertEqual(placed[("DDD", "sell")]["reason"], "thesis_exit")
        self.assertEqual(placed[("DDD", "sell")]["quantity"], 10)
        self.assertEqual(placed[("AAA", "buy")]["quantity"], 8)
        self.assertEqual(placed[("BBB", "buy")]["quantity"], 20)
        self.assertEqual(placed[("AAA", "buy")]["thesisId"], "AAA/V#1")
        self.assertTrue(all(item["status"] == "held" for item in placed.values()))
        pending = records.query_pk(orders.PK, "HOLD#")
        self.assertEqual(len(pending), 3)
        self.assertEqual({item["executeAt"] for item in pending}, {"2026-12-07T09:45:00-05:00"})
        self.assertTrue(any("fewer than the minimum" in note for note in result["notes"]))

    def test_a_pass_thesis_is_not_bought(self) -> None:
        records = _book()
        _propose(records)
        self.assertNotIn("CCC", {item["symbol"] for item in _orders(records)})

    def test_the_same_run_is_proposed_once(self) -> None:
        records = _book()
        _propose(records)
        again = _propose(records)
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(len(_orders(records)), 3)

    def test_an_older_pending_hold_on_the_same_name_is_superseded(self) -> None:
        records = _book()
        orders.propose(
            [{"symbol": "DDD", "side": "sell", "quantity": 5, "reason": "risk_trim"}],
            {"DDD": "thesis"},
            "hash",
            "risk_trim",
            {"DDD": 50.0},
            records=records,
            batch_id="daily-2026-12-03",
        )
        holds.create_for_batch("daily-2026-12-03", records, today=date(2026, 12, 3))
        result = _propose(records)
        self.assertEqual(result["superseded"], 1)
        old = [item for item in records.query_pk(orders.PK, "HOLD#") if item["batchId"] == "daily-2026-12-03"]
        self.assertEqual(old[0]["status"], "expired")
        self.assertEqual(old[0]["note"], "superseded")
        order = records.get(orders.PK, f"ORDER#{old[0]['orderId']}")
        assert order is not None
        self.assertEqual(order["status"], "expired")

    def test_a_buy_breaker_leaves_only_the_sales(self) -> None:
        records = _book()
        breakers.trip("drawdown_halt", "drawdown", {}, records, "2026-12-04")
        result = _propose(records)
        placed = {(item["symbol"], item["side"]): item for item in _orders(records)}
        self.assertEqual(placed[("DDD", "sell")]["quantity"], 10)
        self.assertEqual(placed[("AAA", "buy")]["quantity"], 2)
        self.assertEqual(placed[("BBB", "buy")]["quantity"], 6)
        self.assertIn("Buys are limited to sale proceeds.", result["notes"])

    def test_the_shadow_book_drops_a_name_with_no_price(self) -> None:
        records = _book()
        rows = [
            {"symbol": "AAA", "rank": 1, "sector": "tech", "composite": 2.0},
            {"symbol": "ZZZ", "rank": 2, "sector": "tech", "composite": 1.0},
        ]
        theses = [
            {**THESES[0], "citations": ["F1"]},
            {
                "symbol": "ZZZ",
                "sk": "V#9",
                "decision": "buy",
                "status": "active",
                "citations": ["F1"],
                "positionEffect": "open",
            },
        ]
        _propose(records, screen_rows=rows, theses=theses, closes={"AAA": 100.0, "BBB": 40.0, "DDD": 50.0})
        shadow = records.get("SHADOW#paper", "BOOK#2026-12-04")
        assert shadow is not None
        self.assertIn("AAA", shadow["symbols"])
        self.assertNotIn("ZZZ", shadow["symbols"])

    def test_a_held_name_without_a_price_fails_the_proposal(self) -> None:
        records = _book()
        result = _propose(records, closes={"AAA": 100.0, "BBB": 40.0})
        self.assertFalse(result["ok"])
        self.assertEqual(result["symbols"], ["DDD"])
        self.assertEqual(_orders(records), [])

    def test_the_rebalance_brief_is_sent_once_when_email_is_on(self) -> None:
        from email import policy
        from email.message import EmailMessage
        from email.parser import BytesParser

        records = _book()

        class _Client:
            def __init__(self) -> None:
                self.payloads: list[dict[str, Any]] = []

            def send_email(self, **payload: Any) -> dict[str, str]:
                self.payloads.append(payload)
                return {"MessageId": "msg-1"}

        client = _Client()
        env = {
            "BRIEF_RECIPIENT_EMAIL": "owner@example.com",
            "MAIL_SENDING_DOMAIN": "example.com",
            "BRIEF_FROM_LOCAL_PART": "brief",
        }
        with (
            patch.dict(os.environ, env),
            patch("kill_switch.is_enabled", side_effect=lambda name: name == "briefEmailEnabled"),
            patch("mail_outbound.ses_client", return_value=client),
        ):
            first = _propose(records)
            second = _propose(records)
        self.assertTrue(first["brief"]["sent"])
        self.assertEqual(second["status"], "unchanged")
        self.assertEqual(len(client.payloads), 1)
        content = client.payloads[0]["Content"]
        assert isinstance(content, dict)
        raw = content["Raw"]
        assert isinstance(raw, dict)
        data = raw["Data"]
        assert isinstance(data, bytes)
        parsed = BytesParser(policy=policy.default).parsebytes(data)
        assert isinstance(parsed, EmailMessage)
        self.assertEqual(str(parsed["Subject"]), "[Finding Alpha] Rebalance brief 2026-12-04: 3 orders planned")
        body = parsed.get_body(preferencelist=("plain",))
        assert isinstance(body, EmailMessage)
        text = body.get_content()
        self.assertIn("Entering AAA: Durable pricing power. Low debt.", text)
        self.assertNotIn("Third sentence", text)
        self.assertNotIn("$", text)

    def test_a_failed_proposal_fails_the_parent_job_row(self) -> None:
        with (
            patch("rebalance_chain.propose", return_value={"ok": False, "status": "failed"}),
            patch("job_runs.settle_monthly_rebalance") as settle,
        ):
            rebalance_chain.after_committee("run-1", "succeeded", {"buy": 1})
        settle.assert_called_once_with("run-1", "proposal_failed", {"buy": 1})

    def test_a_failed_committee_does_not_propose(self) -> None:
        with (
            patch("rebalance_chain.propose") as propose,
            patch("job_runs.settle_monthly_rebalance") as settle,
        ):
            rebalance_chain.after_committee("run-1", "failed", {})
        propose.assert_not_called()
        settle.assert_called_once_with("run-1", "failed", {})


if __name__ == "__main__":
    unittest.main()
