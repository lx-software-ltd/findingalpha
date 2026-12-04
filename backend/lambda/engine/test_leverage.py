"""Every leverage branch, and the cap."""

from __future__ import annotations

import unittest

import leverage
from limits import HARD_LEVERAGE_CAP

REGISTER = {
    "leverage": {
        "hardCap": 1.5,
        "levels": [1.0, 1.25, 1.5],
        "stepUp": {"maxBenchmarkVolatility20": 0.15, "maxPortfolioDrawdown": 0.05},
        "stepDown": {"toOneAtPortfolioDrawdown": 0.10, "toOneAtBenchmarkVolatility20": 0.25},
        "haltBuysAtPortfolioDrawdown": 0.20,
    }
}


def _market(**overrides: float) -> dict[str, float]:
    state = {"last": 120.0, "sma50": 110.0, "sma200": 100.0, "volatility20": 0.10}
    state.update(overrides)
    return state


class LeverageTest(unittest.TestCase):
    def test_a_short_history_is_missing_and_the_level_is_one(self) -> None:
        self.assertIsNone(leverage.market_state([100.0] * 199))
        self.assertEqual(leverage.target_level(1.5, None, 0.0, REGISTER, True, True), 1.0)

    def test_market_state_uses_the_last_200_closes(self) -> None:
        closes = [float(100 + index) for index in range(200)]
        state = leverage.market_state(closes)
        assert state is not None
        self.assertEqual(state["last"], 299.0)
        self.assertAlmostEqual(state["sma200"], sum(closes) / 200)
        self.assertGreater(state["volatility20"], 0)

    def test_drawdown_is_the_fall_from_the_peak(self) -> None:
        self.assertAlmostEqual(leverage.drawdown([100, 80, 90]), 0.10)
        self.assertEqual(leverage.drawdown([]), 0.0)

    def test_step_down_on_drawdown_price_or_volatility(self) -> None:
        calm = _market()
        self.assertFalse(leverage.step_down_required(calm, 0.0, REGISTER))
        self.assertTrue(leverage.step_down_required(calm, 0.10, REGISTER))
        self.assertTrue(leverage.step_down_required(_market(last=90), 0.0, REGISTER))
        self.assertTrue(leverage.step_down_required(_market(volatility20=0.25), 0.0, REGISTER))

    def test_step_up_needs_every_condition(self) -> None:
        self.assertTrue(leverage.step_up_allowed(_market(), 0.04, REGISTER))
        self.assertFalse(leverage.step_up_allowed(_market(sma50=90), 0.0, REGISTER))
        self.assertFalse(leverage.step_up_allowed(_market(), 0.06, REGISTER))
        self.assertFalse(leverage.step_up_allowed(_market(volatility20=0.16), 0.0, REGISTER))
        self.assertFalse(leverage.step_up_allowed(None, 0.0, REGISTER))

    def test_disabled_or_step_down_returns_one(self) -> None:
        self.assertEqual(leverage.target_level(1.5, _market(), 0.0, REGISTER, False, True), 1.0)
        self.assertEqual(leverage.target_level(1.25, _market(), 0.10, REGISTER, True, False), 1.0)

    def test_one_notch_per_rebalance_and_never_two(self) -> None:
        stepped = leverage.target_level(1.0, _market(), 0.0, REGISTER, True, True)
        self.assertEqual(stepped, 1.25)
        self.assertNotEqual(stepped, 1.5)
        self.assertEqual(leverage.target_level(1.25, _market(), 0.0, REGISTER, True, True), 1.5)
        self.assertEqual(leverage.target_level(1.5, _market(), 0.0, REGISTER, True, True), 1.5)

    def test_between_rebalances_the_level_stays(self) -> None:
        self.assertEqual(leverage.target_level(1.25, _market(), 0.0, REGISTER, True, False), 1.25)

    def test_no_input_can_exceed_the_hard_cap(self) -> None:
        register = {**REGISTER, "leverage": {**REGISTER["leverage"], "hardCap": 3, "levels": [1.0, 1.25, 2.0]}}
        for current in (0.5, 1.0, 1.25, 1.5, 4.0):
            level = leverage.target_level(current, _market(), 0.0, register, True, True)
            self.assertLessEqual(level, HARD_LEVERAGE_CAP)
            self.assertLessEqual(level, 1.5)

    def test_buys_halt_at_the_drawdown(self) -> None:
        self.assertFalse(leverage.buys_halted(0.19, REGISTER))
        self.assertTrue(leverage.buys_halted(0.20, REGISTER))

    def test_a_margin_call_at_one_and_a_half_needs_about_a_52_percent_fall(self) -> None:
        self.assertAlmostEqual(leverage.margin_call_fall(1.5, 0.30), 0.55 / 1.05, places=6)


if __name__ == "__main__":
    unittest.main()
