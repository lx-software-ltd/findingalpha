"""Trend factors, checked against arithmetic written out here."""

from __future__ import annotations

import math
import unittest

import factors_trend


class TrendFactorTest(unittest.TestCase):
    def test_momentum_and_the_moving_average(self) -> None:
        closes: list[float | None] = []
        closes.extend([100.0] * 252)
        closes.append(121.0)
        # t-252 and t-21 are both 100. Momentum is 0.
        self.assertEqual(factors_trend.momentum_12_1({"closes": closes}, {}), 0)
        rising = [float(index) for index in range(1, 201)]
        self.assertAlmostEqual(factors_trend.above_sma200({"closes": rising}, {}) or 0, 200 / (sum(rising) / 200) - 1)
        self.assertIsNone(factors_trend.volatility_252({"closes": [100.0] * 10}, {}))

    def test_a_missing_price_and_a_zero_past_price_are_none(self) -> None:
        closes: list[float | None] = [100.0] * 253
        closes[-22] = None
        self.assertIsNone(factors_trend.momentum_12_1({"closes": closes}, {}))
        closes[-22] = 100.0
        closes[0] = 0.0
        self.assertIsNone(factors_trend.momentum_12_1({"closes": closes}, {}))

    def test_volatility_of_a_flat_price_is_zero(self) -> None:
        self.assertEqual(factors_trend.volatility_252({"closes": [100.0] * 253}, {}), 0)

    def test_a_zero_average_is_none(self) -> None:
        self.assertIsNone(factors_trend.above_sma200({"closes": [0.0] * 200}, {}))

    def test_beta_matches_spy_and_a_flat_stock_is_zero(self) -> None:
        returns = [0.01 if index % 2 == 0 else -0.01 for index in range(252)]

        def closes_from(steps: list[float]) -> list[float]:
            series = [100.0]
            for step in steps:
                series.append(series[-1] * math.exp(step))
            return series

        spy = closes_from(returns)
        twice = closes_from([step * 2 for step in returns])
        self.assertAlmostEqual(factors_trend.beta_252({"closes": spy, "benchmarkCloses": spy}, {}) or 0, 1)
        self.assertAlmostEqual(factors_trend.beta_252({"closes": twice, "benchmarkCloses": spy}, {}) or 0, 2)
        self.assertEqual(factors_trend.beta_252({"closes": [100.0] * 253, "benchmarkCloses": spy}, {}), 0)

    def test_beta_needs_252_aligned_returns(self) -> None:
        spy = [100 * math.exp(0.01 * index) for index in range(253)]
        short = {"closes": spy[:100], "benchmarkCloses": spy[:100]}
        self.assertIsNone(factors_trend.beta_252(short, {}))
        gapped: list[float | None] = list(spy)
        gapped[10] = None
        self.assertIsNone(factors_trend.beta_252({"closes": gapped, "benchmarkCloses": spy}, {}))
        self.assertIsNone(factors_trend.beta_252({"closes": spy, "benchmarkCloses": [100.0] * 253}, {}))

    def test_a_missing_close_is_dropped_and_older_days_fill_the_year(self) -> None:
        returns = [0.01 if index % 2 == 0 else -0.01 for index in range(260)]

        def closes_from(steps: list[float]) -> list[float]:
            series = [100.0]
            for step in steps:
                series.append(series[-1] * math.exp(step))
            return series

        spy = closes_from(returns)
        stock: list[float | None] = list(spy)
        stock[-5] = None
        beta = factors_trend.beta_252({"betaCloses": stock, "benchmarkCloses": spy}, {})
        self.assertAlmostEqual(beta or 0, 1)


if __name__ == "__main__":
    unittest.main()
