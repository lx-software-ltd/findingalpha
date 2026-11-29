"""Doctrine passages for one committee run. Built once and stored with the run."""

from __future__ import annotations

from typing import Any, Callable

import committee_contract

_PASSAGE_CHARS = 1200
Retrieve = Callable[[str, int, list[str]], list[dict[str, Any]]]


def pack(*, retrieve: Retrieve | None = None, top_k: int | None = None) -> dict[str, Any]:
    """Number book passages ``K1..`` and journal lessons ``J1..``. Journal is lower authority."""
    contract = committee_contract.load()
    fetch = retrieve or _retrieve
    limit = int(top_k if top_k is not None else contract["doctrineTopK"])
    passages: list[dict[str, str]] = []
    for question in contract["doctrineQuestions"]:
        rows = fetch(str(question["query"]), limit, ["theory", "formula-notes"])
        for row in rows:
            passages.append(
                {
                    "id": f"K{len(passages) + 1}",
                    "document": str(row.get("document") or ""),
                    "locator": str(row.get("locator") or ""),
                    "text": str(row.get("text") or "")[:_PASSAGE_CHARS],
                    "question": str(question.get("id") or ""),
                }
            )
    lessons: list[dict[str, str]] = []
    for row in fetch("lessons from past committee reviews", limit, ["journal"]):
        lessons.append(
            {
                "id": f"J{len(lessons) + 1}",
                "document": str(row.get("document") or ""),
                "locator": str(row.get("locator") or ""),
                "text": str(row.get("text") or "")[:_PASSAGE_CHARS],
            }
        )
    return {"passages": passages, "lessons": lessons}


def _retrieve(query: str, top_k: int, source_types: list[str]) -> list[dict[str, Any]]:
    import kb_client

    return kb_client.retrieve(query, top_k=top_k, source_types=source_types, cache=True)
