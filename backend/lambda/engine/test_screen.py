"""Hard filters, the shortlist, and a stored screen."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

import market_files
import methodology
import s3io
import screen
import share_count
from botocore.exceptions import ClientError


def _row(symbol: str, **overrides: object) -> dict:
    base: dict = {
        "symbol": symbol,
        "composite": 1,
        "operatingIncome_ttm": 10,
        "freeCashFlow_ttm": 4,
        "netDebtToEbitda": 1,
        "longTermDebt": 10,
        "shortTermDebt": 0,
        "cash": 0,
    }
    base.update(overrides)
    return base


class ScreenTest(unittest.TestCase):
    def test_negative_ebitda_passes_only_when_the_company_has_net_cash(self) -> None:
        register = methodology.load()
        cash = _row("CASH", netDebtToEbitda=None, longTermDebt=0, shortTermDebt=0, cash=5)
        levered = _row("DEBT", netDebtToEbitda=None, longTermDebt=10, shortTermDebt=0, cash=0)
        self.assertTrue(screen.passes(cash, register))
        self.assertEqual(screen.failed_filters(cash, register), [])
        self.assertEqual(screen.failed_filters(levered, register), ["debtCeiling"])

    def test_a_missing_composite_or_a_failed_filter_stays_off_the_shortlist(self) -> None:
        register = methodology.load()
        register["screen"]["shortlistSize"] = 1
        rows = [
            _row("LOW", composite=1),
            _row("HIGH", composite=5),
            _row("LOSS", operatingIncome_ttm=-1, composite=9),
            _row("EMPTY", composite=None),
        ]
        picked = screen.shortlist(rows, register)
        self.assertEqual([row["symbol"] for row in picked], ["HIGH"])

    def test_thirty_companies_rank_only_the_names_that_pass(self) -> None:
        register = methodology.load()
        register["screen"]["shortlistSize"] = 5
        rows = [_company(register, f"S{index:02d}", index) for index in range(30)]
        rows.append(_company(register, "FAIL", 100, income=-1))
        rows.append(_company(register, "EMPTY", 100, present=False))
        rows.extend([_company(register, symbol, 12) for symbol in ("MMM", "AAA")])
        scored = screen.score(rows, register)
        by_symbol = {row["symbol"]: row for row in scored}
        self.assertIsNone(by_symbol["FAIL"]["rank"])
        self.assertEqual(by_symbol["FAIL"]["failedFilters"], ["positiveOperatingIncome"])
        self.assertIsNone(by_symbol["EMPTY"]["rank"])
        self.assertEqual(by_symbol["EMPTY"]["failedFilters"], ["composite"])
        ranked = sorted((row for row in scored if row["rank"] is not None), key=lambda row: row["rank"])
        self.assertEqual([row["symbol"] for row in ranked[:5]], ["S29", "S28", "S27", "S26", "S25"])
        self.assertLess(by_symbol["AAA"]["rank"], by_symbol["MMM"]["rank"])
        table = _Table()
        bucket = _Bucket()
        screen.publish("2017-02-28", scored, register, bucket="data", client=bucket, table=table)
        screen.publish("2017-02-28", scored, register, bucket="data", client=bucket, table=table)
        stored = list(s3io.get_jsonl_gz("data", "screens/date=2017-02-28/scores.jsonl.gz", client=bucket))
        self.assertEqual([row["symbol"] for row in stored], sorted(row["symbol"] for row in scored))
        self.assertEqual(len(table.query_pk("SCREEN#2017-02-28", "RANK#")), 5)

    def test_the_screen_uses_the_close_on_its_date(self) -> None:
        bucket = _Bucket()
        pit = [
            {
                "field": "sharesOutstanding",
                "kind": "stock",
                "tag": "dei:EntityCommonStockSharesOutstanding",
                "start": "2017-02-28",
                "end": "2017-02-28",
                "value": 10,
                "filed": "2017-02-28",
                "form": "10-Q",
            }
        ]
        s3io.put_json("data", "reference/calendar/year=2017.json", {"sessions": ["2017-02-28"]}, client=bucket)
        s3io.put_jsonl_gz(
            "data",
            "prices/raw/date=2017-02-28/bars.jsonl.gz",
            [{"symbol": "AAA", "close": 12, "volume": 1}],
            client=bucket,
        )
        s3io.put_jsonl_gz(
            "data",
            "prices/adj/part=000/bars.jsonl.gz",
            [{"symbol": "AAA", "date": "2017-02-28", "close": 12}, {"symbol": "BBB", "date": "2017-02-28", "close": 8}],
            client=bucket,
        )
        s3io.put_jsonl_gz("data", "fundamentals/pit/cik=0000000001/facts.jsonl.gz", pit, client=bucket)
        market = screen.load_market("2017-02-28", bucket="data", client=bucket)
        self.assertEqual(sorted(market["bars"]), ["AAA", "BBB"])
        body = screen._snapshot(
            {"symbol": "AAA", "cik": "0000000001", "close": 999, "marketCap": 9990},
            "2017-02-28",
            bucket,
            market,
            bucket="data",
        )
        self.assertEqual(body["marketCap"], 120)
        later = dict(pit[0])
        later["end"] = "2026-07-31"
        later["start"] = "2026-07-31"
        later["filed"] = "2026-08-10"
        later["value"] = 400
        s3io.put_jsonl_gz("data", "fundamentals/pit/cik=0000000001/facts.jsonl.gz", [*pit, later], client=bucket)
        market = screen.load_market("2017-02-28", bucket="data", client=bucket)
        body = screen._snapshot(
            {"symbol": "AAA", "cik": "0000000001", "close": 999, "marketCap": 9990},
            "2017-02-28",
            bucket,
            market,
            bucket="data",
        )
        self.assertEqual(body["marketCap"], 120)
        self.assertEqual(set(market["bars"]["AAA"][0]), {"date", "close"})
        s3io.put_jsonl_gz("data", "fundamentals/pit/cik=0000000001/facts.jsonl.gz", [], client=bucket)
        s3io.put_json(
            "data",
            "reference/shares/cik=0000000001.json",
            {"attempts": {"acc": {"filed": "2017-02-28", "end": "2017-02-28", "value": 10}}},
            client=bucket,
        )
        covered = screen._snapshot(
            {"symbol": "AAA", "cik": "0000000001", "close": 999, "marketCap": 9990},
            "2017-02-28",
            bucket,
            market,
            bucket="data",
        )
        self.assertEqual(covered["marketCap"], 120)
        s3io.put_json(
            "data",
            "reference/shares/cik=0000000001.json",
            {"attempts": {"acc": {"filed": "2018-04-01", "end": "2018-03-31", "value": 10}}},
            client=bucket,
        )
        future = screen._snapshot(
            {"symbol": "AAA", "cik": "0000000001", "close": 12, "marketCap": 9990},
            "2017-02-28",
            bucket,
            market,
            bucket="data",
        )
        self.assertEqual(future["marketCap"], 9990)

    def test_the_screen_keeps_the_closes_the_trend_factors_read(self) -> None:
        bucket = _Bucket()
        sessions = [f"2016-{(index // 28) + 1:02d}-{(index % 28) + 1:02d}" for index in range(255)]
        s3io.put_json("data", "reference/calendar/year=2016.json", {"sessions": sessions}, client=bucket)
        s3io.put_jsonl_gz(
            "data",
            "prices/adj/part=000/bars.jsonl.gz",
            [
                {"symbol": "AAA", "date": sessions[0], "open": 1, "close": 4, "volume": 9},
                {"symbol": "AAA", "date": sessions[-254], "open": 1, "close": 5, "volume": 9},
                {"symbol": "AAA", "date": sessions[-1], "open": 1, "close": 6, "volume": 9},
            ],
            client=bucket,
        )
        market = screen.load_market(sessions[-1], bucket="data", client=bucket)
        kept = [bar["date"] for bar in market["bars"]["AAA"]]
        self.assertNotIn(sessions[0], kept)
        self.assertEqual(kept, [sessions[-254], sessions[-1]])
        self.assertEqual(market["factor_sessions"][0], sessions[-254])
        self.assertEqual(len(market["factor_sessions"]), 254)


def _company(register: dict, symbol: str, level: int, *, income: float = 10, present: bool = True) -> dict:
    weights = register["composite"]["groupWeights"]
    row = {
        "symbol": symbol,
        "name": symbol,
        "sector": "tech",
        "operatingIncome_ttm": income,
        "freeCashFlow_ttm": 4,
        "longTermDebt": 0,
        "shortTermDebt": 0,
        "cash": 1,
    }
    for factor in register["factors"]:
        if not present:
            row[factor["id"]] = None
            continue
        if factor["id"] in {"netDebtToEbitda", "accruals"}:
            row[factor["id"]] = 1
        elif factor["group"] in weights or factor["group"] == "reported":
            row[factor["id"]] = level
    return row


class _Table:
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict] = {}

    def put(self, item: dict) -> None:
        self.rows[(item["pk"], item["sk"])] = dict(item)

    def delete(self, pk: str, sk: str) -> None:
        self.rows.pop((pk, sk), None)

    def query_pk(self, pk: str, prefix: str = "") -> list[dict]:
        return [item for (key, sk), item in self.rows.items() if key == pk and sk.startswith(prefix)]


class _Body:
    def __init__(self, payload: bytes) -> None:
        self._buffer = io.BytesIO(payload)

    def read(self, n: int = -1) -> bytes:
        return self._buffer.read(n)

    def close(self) -> None:
        self._buffer.close()


class _Bucket:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        del ContentType
        self.objects[(Bucket, Key)] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict:
        return {"Body": _Body(self.objects[(Bucket, Key)])}

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, str]:
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}

    def list_objects_v2(self, *, Bucket: str, Prefix: str, ContinuationToken: str = "") -> dict[str, object]:
        keys = sorted(key for bucket, key in self.objects if bucket == Bucket and key.startswith(Prefix))
        start = int(ContinuationToken or "0")
        page = keys[start : start + 1000]
        return {"Contents": [{"Key": key} for key in page], "IsTruncated": False}


class SplitLookbackTest(unittest.TestCase):
    def test_the_window_reaches_a_split_before_the_year_ago_filing(self) -> None:
        self.assertGreaterEqual(market_files.SPLIT_LOOKBACK_DAYS, 365 + share_count.MAX_AGE_DAYS)
        old = "2022-06-01"
        key = f"corporate-actions/date={old}/actions.jsonl.gz"
        row = {"symbol": "AAA", "exDate": old, "splitFrom": 1, "splitTo": 2}
        with patch("s3io.list_keys", return_value=[key]), patch("s3io.get_jsonl_gz", return_value=[row]):
            found = market_files.splits_until("data", "2024-09-01")
            short = market_files.splits_until("data", "2024-09-01", lookback_days=500)
        self.assertEqual(found["AAA"], [(old, 2.0)])
        self.assertEqual(short, {})


if __name__ == "__main__":
    unittest.main()
