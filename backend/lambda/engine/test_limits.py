"""One case per limit, plus a seeded sweep of random batches."""

from __future__ import annotations

import random
import unittest
from typing import Any

from limits import HARD_LEVERAGE_CAP, check_batch

REGISTER = {
    "portfolio": {"maxPositionWeightHard": 0.10, "maxSectorWeight": 0.25},
    "execution": {"maxOrderWeight": 0.12, "maxOrdersPerDay": 40},
    "leverage": {"hardCap": 1.5},
}


def _check(
    equity: float = 100.0,
    positions: dict[str, float] | None = None,
    orders: list[dict[str, Any]] | None = None,
    prices: dict[str, float] | None = None,
    register: dict[str, Any] | None = None,
    target_level: float = 1.0,
    universe: set[str] | None = None,
    sectors: dict[str, str] | None = None,
    buys_halted: bool = False,
) -> list[str]:
    return check_batch(
        equity,
        {} if positions is None else positions,
        [] if orders is None else orders,
        {"AAA": 10.0} if prices is None else prices,
        REGISTER if register is None else register,
        target_level,
        universe={"AAA"} if universe is None else universe,
        sectors={"AAA": "tech"} if sectors is None else sectors,
        buys_halted=buys_halted,
    )


def _buy(symbol: str = "AAA", quantity: float = 1) -> dict[str, Any]:
    return {"symbol": symbol, "side": "buy", "quantity": quantity, "thesisId": "t1"}


class LimitsTest(unittest.TestCase):
    def test_the_hard_cap_is_one_and_a_half(self) -> None:
        self.assertEqual(HARD_LEVERAGE_CAP, 1.5)

    def test_a_clean_batch_passes(self) -> None:
        self.assertEqual(_check(orders=[_buy(quantity=1)]), [])

    def test_exposure_blocks_a_buy_above_the_cap(self) -> None:
        reasons = _check(orders=[_buy(quantity=16)], target_level=1.5)
        self.assertIn("exposure", reasons)

    def test_exposure_at_the_cap_passes(self) -> None:
        # Fifteen names at 0.10, three to a sector: exposure 1.50, each sector 0.30.
        symbols = [f"N{index}" for index in range(15)]
        self.assertEqual(
            _check(
                equity=1000,
                orders=[_buy(symbol, 100) for symbol in symbols],
                prices={symbol: 1.0 for symbol in symbols},
                target_level=1.5,
                universe=set(symbols),
                sectors={symbol: f"s{index // 3}" for index, symbol in enumerate(symbols)},
            ),
            [],
        )

    def test_rounding_tolerance_is_half_a_percent_on_exposure_only(self) -> None:
        inside = _check(equity=1000, orders=[_buy(quantity=1504)], prices={"AAA": 1.0}, target_level=1.5)
        outside = _check(equity=1000, orders=[_buy(quantity=1506)], prices={"AAA": 1.0}, target_level=1.5)
        self.assertNotIn("exposure", inside)
        self.assertIn("exposure", outside)

    def test_target_level_and_the_register_cannot_raise_the_hard_cap(self) -> None:
        register = {**REGISTER, "leverage": {"hardCap": 3}}
        reasons = _check(orders=[_buy(quantity=16)], register=register, target_level=2)
        self.assertIn("exposure", reasons)

    def test_a_lower_target_level_binds(self) -> None:
        # 11 * 10 / 100 = 1.1, under 1.5 and over a target of 1.0.
        reasons = _check(orders=[_buy(quantity=11)], target_level=1.0)
        self.assertIn("exposure", reasons)

    def test_a_position_over_the_hard_weight_is_blocked(self) -> None:
        # 11 / 100 = 0.11. Exposure 0.11 is inside a target of 1.5.
        reasons = _check(equity=100, orders=[_buy(quantity=11)], prices={"AAA": 1.0}, target_level=1.5)
        self.assertIn("position:AAA", reasons)
        self.assertNotIn("exposure", reasons)

    def test_a_position_at_the_hard_weight_passes(self) -> None:
        self.assertEqual(
            _check(equity=1000, orders=[_buy(quantity=100)], prices={"AAA": 1.0}, target_level=1.5),
            [],
        )

    def test_a_sector_over_its_weight_times_the_target_is_blocked(self) -> None:
        symbols = ["AAA", "BBB", "CCC", "DDD"]
        positions = {symbol: 70.0 for symbol in symbols}
        reasons = _check(
            equity=1000,
            positions=positions,
            orders=[_buy("EEE", 1)],
            prices={symbol: 1.0 for symbol in [*symbols, "EEE"]},
            target_level=1.0,
            universe={*symbols, "EEE"},
            sectors={symbol: "ind" for symbol in symbols} | {"EEE": "other"},
        )
        self.assertIn("sector:ind", reasons)

    def test_sector_room_grows_with_the_target_level(self) -> None:
        symbols = ["AAA", "BBB", "CCC", "DDD"]
        positions = {symbol: 70.0 for symbol in symbols}
        # 280 / 1000 = 0.28. At target 1.0 the sector cap is 0.25. At 1.5 it is 0.375.
        blocked = _check(
            equity=1000,
            positions=positions,
            orders=[_buy("EEE", 1)],
            prices={symbol: 1.0 for symbol in [*symbols, "EEE"]},
            target_level=1.0,
            universe={*symbols, "EEE"},
            sectors={symbol: "ind" for symbol in symbols} | {"EEE": "other"},
        )
        allowed = _check(
            equity=1000,
            positions=positions,
            orders=[_buy("EEE", 1)],
            prices={symbol: 1.0 for symbol in [*symbols, "EEE"]},
            target_level=1.5,
            universe={*symbols, "EEE"},
            sectors={symbol: "ind" for symbol in symbols} | {"EEE": "other"},
        )
        self.assertIn("sector:ind", blocked)
        self.assertNotIn("sector:ind", allowed)

    def test_a_sell_is_allowed_while_exposure_is_above_the_cap(self) -> None:
        reasons = _check(
            positions={"AAA": 20},
            orders=[{"symbol": "AAA", "side": "sell", "quantity": 1, "thesisId": "t1"}],
        )
        self.assertEqual(reasons, [])

    def test_a_negative_resulting_quantity_is_blocked(self) -> None:
        reasons = _check(orders=[{"symbol": "AAA", "side": "sell", "quantity": 1, "thesisId": "t1"}])
        self.assertIn("negative_quantity:AAA", reasons)

    def test_a_buy_outside_the_universe_is_blocked(self) -> None:
        reasons = _check(orders=[_buy()], universe=set())
        self.assertIn("outside_universe:AAA", reasons)

    def test_a_held_name_outside_the_universe_must_be_sold(self) -> None:
        held = _check(
            positions={"OUT": 1},
            orders=[_buy()],
            prices={"AAA": 10.0, "OUT": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech", "OUT": "old"},
        )
        sold = _check(
            positions={"OUT": 1},
            orders=[_buy(), {"symbol": "OUT", "side": "sell", "quantity": 1, "thesisId": "t1"}],
            prices={"AAA": 10.0, "OUT": 10.0},
            universe={"AAA"},
            sectors={"AAA": "tech", "OUT": "old"},
        )
        self.assertIn("outside_universe:OUT", held)
        self.assertNotIn("outside_universe:OUT", sold)

    def test_selling_a_name_that_left_the_universe_is_allowed(self) -> None:
        reasons = _check(
            positions={"OUT": 5},
            orders=[{"symbol": "OUT", "side": "sell", "quantity": 1, "thesisId": "t1"}],
            prices={"OUT": 10.0},
            universe=set(),
            sectors={"OUT": "old"},
        )
        self.assertEqual(reasons, [])

    def test_an_order_over_the_max_weight_is_blocked(self) -> None:
        reasons = _check(orders=[_buy(quantity=2)], prices={"AAA": 10.0})
        # 20 / 100 = 0.20, over 0.12, and exposure 0.20 is inside the cap.
        self.assertIn("order_too_large:AAA", reasons)
        sell = _check(
            positions={"AAA": 20},
            orders=[{"symbol": "AAA", "side": "sell", "quantity": 13, "thesisId": "t1"}],
        )
        self.assertNotIn("order_too_large:AAA", sell)
        self.assertEqual(sell, [])

    def test_too_many_orders_is_blocked(self) -> None:
        symbols = [f"S{i:02d}" for i in range(41)]
        orders = [_buy(symbol, 1) for symbol in symbols]
        prices = {symbol: 0.1 for symbol in symbols}
        reasons = _check(
            orders=orders,
            prices=prices,
            universe=set(symbols),
            sectors={symbol: "mix" for symbol in symbols},
            target_level=1.5,
        )
        self.assertIn("too_many_orders", reasons)
        kept = _check(
            orders=orders[:40],
            prices=prices,
            universe=set(symbols),
            sectors={symbol: "mix" for symbol in symbols},
            target_level=1.5,
        )
        self.assertNotIn("too_many_orders", kept)

    def test_an_order_without_a_thesis_is_blocked(self) -> None:
        reasons = _check(orders=[{"symbol": "AAA", "side": "buy", "quantity": 1}])
        self.assertIn("missing_thesis:AAA", reasons)

    def test_a_thesis_exit_can_sell_without_a_thesis_id(self) -> None:
        reasons = _check(
            positions={"AAA": 2},
            orders=[{"symbol": "AAA", "side": "sell", "quantity": 1, "reason": "thesis_exit"}],
        )
        self.assertNotIn("missing_thesis:AAA", reasons)

    def test_buys_are_blocked_when_halted_and_sells_are_not(self) -> None:
        self.assertIn("buys_halted", _check(orders=[_buy()], buys_halted=True))
        funded = _check(
            equity=1000,
            positions={"AAA": 10},
            orders=[{"symbol": "AAA", "side": "sell", "quantity": 5, "thesisId": "t1"}, _buy(quantity=4)],
            buys_halted=True,
        )
        self.assertNotIn("buys_halted", funded)
        sell = _check(
            positions={"AAA": 2},
            orders=[{"symbol": "AAA", "side": "sell", "quantity": 1, "thesisId": "t1"}],
            buys_halted=True,
        )
        self.assertEqual(sell, [])

    def test_a_held_name_without_a_sector_does_not_block_another_buy(self) -> None:
        reasons = _check(
            equity=1000,
            positions={"BBB": 1},
            orders=[_buy()],
            prices={"AAA": 10.0, "BBB": 10.0},
            universe={"AAA", "BBB"},
            sectors={"AAA": "tech"},
            target_level=1.5,
        )
        self.assertNotIn("missing_sector:BBB", reasons)
        bought = _check(
            equity=1000,
            orders=[_buy(symbol="BBB")],
            prices={"BBB": 10.0},
            universe={"BBB"},
            sectors={},
            target_level=1.5,
        )
        self.assertIn("missing_sector:BBB", bought)

    def test_a_missing_price_on_a_held_name_blocks_a_buy(self) -> None:
        reasons = _check(
            positions={"BBB": 10},
            orders=[_buy()],
            prices={"AAA": 1.0},
            universe={"AAA", "BBB"},
            sectors={"AAA": "tech", "BBB": "tech"},
            target_level=1.5,
        )
        self.assertIn("missing_price:BBB", reasons)

    def test_a_bad_order_is_not_treated_as_a_sell(self) -> None:
        reasons = _check(orders=[{"symbol": "AAA", "side": "by", "quantity": 20, "thesisId": "t1"}])
        self.assertTrue(any(item.startswith("bad_order:") for item in reasons))
        self.assertNotIn("exposure", reasons)

    def test_equity_that_is_not_positive_blocks_the_batch(self) -> None:
        self.assertEqual(_check(equity=0, orders=[_buy()]), ["equity_not_positive"])

    def test_random_clean_batches_stay_within_the_cap(self) -> None:
        rng = random.Random(1)
        symbols = ["AAA", "BBB", "CCC", "DDD"]
        sectors = {symbol: "tech" if symbol < "CCC" else "health" for symbol in symbols}
        clean = 0
        breached = 0
        for _ in range(1000):
            prices = {symbol: float(rng.randint(1, 10)) for symbol in symbols}
            positions = {symbol: float(rng.randint(0, 3)) for symbol in symbols}
            orders: list[dict[str, Any]] = []
            for symbol in symbols:
                if rng.random() < 0.75:
                    quantity = rng.randint(1, 4) if rng.random() < 0.7 else rng.randint(10, 30)
                    side = "buy" if rng.random() < 0.65 else "sell"
                    orders.append({"symbol": symbol, "side": side, "quantity": quantity, "thesisId": "t1"})
            reasons = check_batch(
                100.0,
                positions,
                orders,
                prices,
                REGISTER,
                1.5,
                universe=set(symbols),
                sectors=sectors,
                buys_halted=False,
            )
            held: dict[str, float] = dict(positions)
            has_buy = False
            for order in orders:
                shares = float(order["quantity"])
                symbol = str(order["symbol"])
                if order["side"] == "buy":
                    held[symbol] = held.get(symbol, 0.0) + shares
                    has_buy = True
                else:
                    held[symbol] = held.get(symbol, 0.0) - shares
            gross = sum(max(quantity, 0.0) * prices[symbol] for symbol, quantity in held.items())
            ratio = gross / 100.0
            if not has_buy:
                self.assertNotIn("exposure", reasons)
                self.assertFalse(any(item.startswith(("position:", "sector:")) for item in reasons))
                continue
            if not reasons:
                clean += 1
                self.assertLessEqual(ratio, 1.5 + 0.005)
            if ratio > 1.5 + 0.005:
                breached += 1
                self.assertIn("exposure", reasons)
        self.assertGreater(clean, 0)
        self.assertGreater(breached, 0)


if __name__ == "__main__":
    unittest.main()
