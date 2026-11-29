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
