"""Doctrine passages are numbered once per question."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import doctrine


class DoctrineTests(unittest.TestCase):
    def test_passages_are_numbered_and_cut(self) -> None:
        calls: list[tuple[str, list[str]]] = []

        def retrieve(query: str, _top_k: int, source_types: list[str]) -> list[dict[str, str]]:
            calls.append((query, source_types))
            if source_types == ["journal"]:
                return [{"document": "note.md", "locator": "", "text": "A lesson."}]
            return [{"document": "book.pdf", "locator": "3", "text": "x" * 1300}]

        packed = doctrine.pack(retrieve=retrieve, top_k=2)
        self.assertEqual(packed["passages"][0]["id"], "K1")
        self.assertEqual(len(packed["passages"][0]["text"]), 1200)
        self.assertEqual(packed["lessons"][0]["id"], "J1")
        self.assertEqual(len(calls), 8)
        self.assertEqual(calls[-1][1], ["journal"])
        again = doctrine.pack(retrieve=retrieve, top_k=2)
        self.assertEqual([item["id"] for item in again["passages"]], [item["id"] for item in packed["passages"]])

    def test_a_heading_with_no_sentence_is_dropped(self) -> None:
        def retrieve(_query: str, _top_k: int, source_types: list[str]) -> list[dict[str, str]]:
            if source_types == ["journal"]:
                return []
            return [
                {"document": "book.pdf", "locator": "543", "text": "COMPANY ANALYSIS AND STOCK VALUATION"},
                {
                    "document": "book.pdf",
                    "locator": "41",
                    "text": "A stock with an 8% to 10% free cash flow yield offers an attractive return.",
                },
            ]

        packed = doctrine.pack(retrieve=retrieve, top_k=2)
        self.assertEqual([item["locator"] for item in packed["passages"]], ["41"] * len(packed["passages"]))

    def test_the_default_retrieve_does_not_treat_cache_as_a_switch(self) -> None:
        seen: dict[str, object] = {}

        def retrieve(query: str, top_k: int | None = None, source_types: list[str] | None = None, **kwargs: object):
            del query, top_k, source_types
            seen["cache"] = kwargs.get("cache")
            return [{"document": "book.pdf", "locator": "1", "text": "A passage."}]

        with patch("kb_client.retrieve", retrieve):
            packed = doctrine.pack(top_k=1)
        self.assertIsNone(seen["cache"])
        self.assertEqual(packed["passages"][0]["id"], "K1")
