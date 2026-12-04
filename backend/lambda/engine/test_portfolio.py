"""Hand-worked portfolio weights and trades."""

from __future__ import annotations

import unittest

import portfolio

REGISTER = {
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
    }
}


def _thesis(symbol: str, conviction: int, decision: str = "buy") -> dict[str, object]:
    return {"symbol": symbol, "decision": decision, "conviction": conviction, "status": "active"}


def _cited_thesis(symbol: str) -> dict[str, object]:
    return {**_thesis(symbol, 4), "citations": ["F1"], "positionEffect": "open"}


class PortfolioTest(unittest.TestCase):
    def test_the_same_input_builds_the_same_weights(self) -> None:
        theses = [_thesis("BBB", 5), _thesis("AAA", 4), _thesis("CCC", 3, "hold")]
        sectors = {str(item["symbol"]): "a" for item in theses}
        first = portfolio.build_target(theses, [{"symbol": "AAA", "composite": 2}], sectors, 1.0, REGISTER)
        second = portfolio.build_target(
            list(reversed(theses)), [{"symbol": "AAA", "composite": 2}], sectors, 1.0, REGISTER
        )
        self.assertEqual(first, second)

    def test_a_hold_on_a_name_not_owned_does_not_open_a_position(self) -> None:
        passing = {**_thesis("PPP", 5, "hold"), "positionEffect": "pass"}
        kept = {**_thesis("KKK", 4, "hold"), "positionEffect": "keep"}
        weights = portfolio.build_target([passing, kept], [], {"PPP": "a", "KKK": "b"}, 1.0, REGISTER)
        self.assertEqual(set(weights), {"KKK"})

    def test_a_name_cap_keeps_the_excess_in_cash(self) -> None:
        theses = [_thesis(f"S{index}", 5) for index in range(3)]
        sectors = {f"S{index}": f"g{index}" for index in range(3)}
        weights = portfolio.build_target(theses, [], sectors, 1.0, REGISTER)
        self.assertTrue(all(weight <= 0.08 + 1e-9 for weight in weights.values()))
        self.assertLess(sum(weights.values()), 0.98)

    def test_excess_weight_is_given_to_uncapped_names(self) -> None:
        theses = [_thesis("HIGH", 5), *[_thesis(f"L{index}", 3) for index in range(19)]]
        sectors = {str(thesis["symbol"]): f"g{index}" for index, thesis in enumerate(theses)}
        weights = portfolio.build_target(theses, [], sectors, 1.5, REGISTER)
        self.assertAlmostEqual(weights["HIGH"], 0.08, places=6)
        self.assertGreater(weights["L0"], 0.75 / 15.5 * 1.48)

    def test_a_sector_stops_taking_names(self) -> None:
        theses = [_thesis(f"S{index}", 5) for index in range(5)]
        weights = portfolio.build_target(theses, [], {f"S{index}": "same" for index in range(5)}, 1.0, REGISTER)
        self.assertEqual(len(weights), 3)

    def test_a_sector_sum_is_scaled_down(self) -> None:
        theses = [_thesis(f"S{index}", 5) for index in range(3)]
        weights = portfolio.build_target(theses, [], {name: "same" for name in ("S0", "S1", "S2")}, 0.5, REGISTER)
        self.assertAlmostEqual(sum(weights.values()), 0.25 * 0.5, places=6)

    def test_twelve_names_cannot_reach_one_and_a_half(self) -> None:
        theses = [_thesis(f"S{index}", 5) for index in range(12)]
        sectors = {f"S{index}": f"g{index}" for index in range(12)}
        weights = portfolio.build_target(theses, [], sectors, 1.5, REGISTER)
        self.assertLessEqual(sum(weights.values()), 12 * 0.08 + 1e-9)
        self.assertLess(sum(weights.values()), 1.5)

    def test_twenty_names_at_one_and_a_half(self) -> None:
        theses = [_thesis(f"S{index:02d}", 4) for index in range(20)]
        sectors = {f"S{index:02d}": f"g{index}" for index in range(20)}
        weights = portfolio.build_target(theses, [], sectors, 1.5, REGISTER)
        self.assertEqual(len(weights), 20)
        self.assertAlmostEqual(sum(weights.values()), 1.48, places=6)

    def test_fewer_than_twelve_names_is_allowed(self) -> None:
        weights = portfolio.build_target([_thesis("AAA", 4)], [], {"AAA": "a"}, 1.0, REGISTER)
        self.assertEqual(list(weights), ["AAA"])
        self.assertTrue(portfolio.under_invested(weights, REGISTER))

    def test_trades_use_whole_shares_and_sells_come_first(self) -> None:
        intents = portfolio.diff(
            {"AAA": 0.25, "BBB": 0.0},
            {"BBB": 1},
            100,
            {"AAA": 10, "BBB": 10},
            REGISTER,
            {"AAA": {"status": "active"}, "BBB": {"status": "active"}},
        )
        self.assertEqual([item["side"] for item in intents], ["sell", "buy"])
        self.assertEqual(intents[1]["quantity"], 2)

    def test_an_exit_sells_the_whole_position(self) -> None:
        intents = portfolio.diff({}, {"AAA": 1}, 1000, {"AAA": 1}, REGISTER, {"AAA": {"status": "exit"}})
        self.assertEqual(
            intents, [{"symbol": "AAA", "side": "sell", "quantity": 1, "weight": 0.001, "reason": "thesis_exit"}]
        )

    def test_a_missing_thesis_is_sold(self) -> None:
        intents = portfolio.diff({}, {"AAA": 4}, 100, {"AAA": 10}, REGISTER, {})
        self.assertEqual(intents[0]["reason"], "thesis_exit")
        self.assertEqual(intents[0]["quantity"], 4)

    def test_turnover_scales_buys_that_exits_do_not_fund(self) -> None:
        buys = portfolio.diff(
            {"AAA": 0.5},
            {},
            100,
            {"AAA": 10},
            REGISTER,
            {"AAA": {"status": "active"}},
        )
        self.assertEqual(buys[0]["quantity"], 5)
        funded = portfolio.diff(
            {"BBB": 0.5},
            {"AAA": 5},
            100,
            {"AAA": 10, "BBB": 10},
            REGISTER,
            {"BBB": {"status": "active"}},
        )
        self.assertEqual(funded[-1]["quantity"], 5)

    def test_an_invested_book_still_caps_turnover(self) -> None:
        intents = portfolio.diff(
            {"AAA": 0.4, "BBB": 0.5},
            {"AAA": 4},
            100,
            {"AAA": 10, "BBB": 10},
            REGISTER,
            {"AAA": {"status": "active"}, "BBB": {"status": "active"}},
        )
        bought = next(item for item in intents if item["symbol"] == "BBB")
        self.assertEqual(bought["quantity"], 2)

    def test_ranks_keep_a_held_name_and_a_cited_avoid_removes_one(self) -> None:
        rows = [{"symbol": f"S{index}", "rank": index + 1, "sector": "a" if index < 3 else "b"} for index in range(8)]
        sectors: dict[str, str] = {str(row["symbol"]): str(row["sector"]) for row in rows}
        rules = {**REGISTER, "portfolio": {**REGISTER["portfolio"], "maxPositions": 4, "sellWhenRankAbove": 6}}
        cited = [_cited_thesis(f"S{index}") for index in range(8) if index != 0] + [
            {"symbol": "S0", "decision": "avoid", "status": "active", "citations": ["F1"]}
        ]
        vetoed = portfolio.build_target(cited, rows, sectors, 1.0, rules, {"S5": 1})
        self.assertNotIn("S0", vetoed)
        self.assertIn("S5", vetoed)
        self.assertEqual(len(vetoed), 4)
        self.assertTrue(all(weight <= 0.08 + 1e-9 for weight in vetoed.values()))
        kept = portfolio.build_target(
            [_cited_thesis("S0"), {"symbol": "S0", "decision": "avoid", "status": "active", "citations": []}],
            rows,
            sectors,
            1.0,
            rules,
            {"S5": 1},
        )
        self.assertIn("S0", kept)

    def test_a_ranked_name_without_a_cited_thesis_is_not_bought(self) -> None:
        rows = [
            {"symbol": "AAA", "rank": 1, "sector": "a"},
            {"symbol": "BBB", "rank": 2, "sector": "b"},
            {"symbol": "CCC", "rank": 3, "sector": "c"},
            {"symbol": "DDD", "rank": 4, "sector": "d"},
        ]
        sectors: dict[str, str] = {str(row["symbol"]): str(row["sector"]) for row in rows}
        weights = portfolio.build_target(
            [
                _cited_thesis("BBB"),
                {
                    "symbol": "CCC",
                    "decision": "hold",
                    "status": "active",
                    "positionEffect": "pass",
                    "citations": ["F1"],
                },
                {"symbol": "AAA", "decision": "buy", "status": "active", "citations": []},
            ],
            rows,
            sectors,
            1.0,
            REGISTER,
            {"AAA": 1},
        )
        self.assertEqual(set(weights), {"AAA", "BBB"})
        omitted = portfolio.build_target([_cited_thesis("BBB")], rows, sectors, 1.0, REGISTER, {"AAA": 1})
        self.assertNotIn("AAA", omitted)
        intents = portfolio.diff(
            omitted, {"AAA": 1}, 1000, {"AAA": 10, "BBB": 10}, REGISTER, {}, require_citations=True
        )
        self.assertEqual(intents[0]["symbol"], "AAA")
        self.assertEqual(intents[0]["side"], "sell")
        self.assertEqual(intents[0]["quantity"], 1)

    def test_a_full_book_fits_five_names_in_one_sector(self) -> None:
        rows = [{"symbol": f"S{index}", "rank": index + 1, "sector": "a" if index < 8 else "b"} for index in range(16)]
        sectors: dict[str, str] = {str(row["symbol"]): str(row["sector"]) for row in rows}
        theses = [_cited_thesis(str(row["symbol"])) for row in rows]
        weights = portfolio.build_target(theses, rows, sectors, 1.0, REGISTER)
        self.assertEqual(sum(1 for symbol in weights if sectors[symbol] == "a"), 5)
        self.assertEqual(sum(1 for symbol in weights if sectors[symbol] == "b"), 5)

    def test_an_uncited_ranked_buy_is_not_added(self) -> None:
        intents = portfolio.diff(
            {"AAA": 0.5},
            {},
            1000,
            {"AAA": 10},
            REGISTER,
            {"AAA": {"status": "active", "decision": "buy"}},
            require_citations=True,
        )
        self.assertEqual(intents, [])

    def test_a_small_weight_change_is_left_alone(self) -> None:
        # 5 shares on 1,000 dollars is a 0.5 percent change, under the 1 percent minimum.
        intents = portfolio.diff(
            {"AAA": 0.105},
            {"AAA": 100},
            1000,
            {"AAA": 1},
            REGISTER,
            {"AAA": {"status": "active"}},
        )
        self.assertEqual(intents, [])


if __name__ == "__main__":
    unittest.main()
