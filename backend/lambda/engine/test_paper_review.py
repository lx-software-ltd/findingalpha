"""Checks from the review of the paper-cycle branch."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import cycle_alert
import daily_check
import execution
import orders
from broker import FakeBroker
from memory_records import MemoryRecords
from test_cycle import _quiet


class PaperReviewTest(unittest.TestCase):
    def test_news_on_a_name_we_do_not_hold_does_not_call_the_model(self) -> None:
        called: list[str] = []

        def triage(thesis: dict[str, str]) -> dict[str, str]:
            called.append(thesis["symbol"])
            return {"assessment": "intact"}

        daily_check.run(
            "2026-12-04",
            **_quiet(  # type: ignore[arg-type]
                committee_enabled=True,
                theses=[
                    {"symbol": "AAA", "status": "active", "killCriteria": []},
                    {"symbol": "BBB", "status": "active", "killCriteria": []},
                ],
                positions={"AAA": Decimal("1")},
                news={"AAA": 6, "BBB": 9},
                triage=triage,
            ),
        )
        self.assertEqual(called, ["AAA"])

    def test_a_fill_records_how_many_shares_traded(self) -> None:
        records = MemoryRecords()
        written = orders.propose(
            [{"symbol": "AAA", "side": "sell", "quantity": 5, "reason": "rebalance"}],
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
        broker.orders = [
            {
                "client_order_id": written[0]["orderId"],
                "status": "partially_filled",
                "filled_qty": "3",
                "filled_avg_price": "10.5",
            }
        ]
        execution.post_trade(broker, records, "2026-12-04T21:30:00Z")
        stored = records.get(orders.PK, f"ORDER#{written[0]['orderId']}")
        assert stored is not None
        self.assertEqual(stored["status"], "partially_filled")
        self.assertEqual(stored["filledQty"], 3.0)
        self.assertEqual(stored["filledAvgPrice"], 10.5)

    def test_an_alert_is_deduped_on_the_hong_kong_date(self) -> None:
        records = MemoryRecords()
        seen: list[str] = []

        def send_alert(*_args: object, **kwargs: object) -> dict[str, bool]:
            seen.append(str(kwargs["date"]))
            return {"sent": True}

        moment = datetime(2026, 12, 4, 20, 30, tzinfo=timezone.utc)
        with (
            patch("kill_switch.is_enabled", return_value=True),
            patch("brief_email.addresses", return_value=("owner@example.com", "brief@example.com")),
            patch("brief_email.ses_sender", return_value=lambda **_kwargs: None),
            patch("brief_email.send_alert", side_effect=send_alert),
            patch("timeutil.utc_now", return_value=moment),
        ):
            cycle_alert.notify("breaker-drawdown", "subject", ["drawdown"], records)
        self.assertEqual(seen, ["2026-12-05"])


if __name__ == "__main__":
    unittest.main()
