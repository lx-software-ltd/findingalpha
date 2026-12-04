"""The smoke order is code. The job refuses without an explicit confirm."""

from __future__ import annotations

import unittest

import trading_jobs
from broker import FakeBroker


class TradingJobsTest(unittest.TestCase):
    def test_smoke_buys_one_share_only_when_trading_is_on(self) -> None:
        broker = FakeBroker()
        skipped = trading_jobs.place_smoke(broker, trading_enabled=False)
        self.assertEqual(skipped["status"], "skipped_disabled")
        self.assertEqual(broker.submitted, [])
        sent = trading_jobs.place_smoke(broker, trading_enabled=True)
        again = trading_jobs.place_smoke(broker, trading_enabled=True, side="sell")
        self.assertEqual(sent["symbol"], "SPY")
        self.assertEqual(broker.submitted[0]["qty"], "1")
        self.assertNotEqual(broker.submitted[0]["client_order_id"], broker.submitted[1]["client_order_id"])
        self.assertEqual(again["side"], "sell")

    def test_the_job_refuses_without_confirm(self) -> None:
        result = trading_jobs.broker_smoke({}, None)
        self.assertEqual(result["error"], "confirm required")
        setup = trading_jobs.broker_setup({"params": {}}, None)
        self.assertEqual(setup["error"], "confirm required")


if __name__ == "__main__":
    unittest.main()
