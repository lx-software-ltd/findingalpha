"""An in-memory records table for tests. Production uses ``store``."""

from __future__ import annotations

from typing import Any

from store import ConditionNotMet


class MemoryRecords:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def get(self, pk: str, sk: str) -> dict[str, Any] | None:
        item = self.items.get((pk, sk))
        return dict(item) if item else None

    def put(self, item: dict[str, Any]) -> None:
        self.items[(str(item["pk"]), str(item["sk"]))] = dict(item)

    def query_pk(self, pk: str, prefix: str = "") -> list[dict[str, Any]]:
        found = [dict(item) for (key, sk), item in self.items.items() if key == pk and sk.startswith(prefix)]
        return sorted(found, key=lambda item: str(item["sk"]))

    def update_conditional(
        self,
        pk: str,
        sk: str,
        expression: str,
        values: dict[str, Any],
        condition: str,
        names: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        del expression
        item = self.items.get((pk, sk))
        if item is None:
            return None
        if not _matches(item, condition, values, names or {}):
            raise ConditionNotMet(pk)
        previous = dict(item)
        labels = names or {}
        for key, value in values.items():
            if key.startswith(":set_"):
                field = key[len(":set_") :]
                item[labels.get(f"#{field}", field)] = value
        return previous


def _matches(item: dict[str, Any], condition: str, values: dict[str, Any], names: dict[str, str]) -> bool:
    """``#status = :from`` and the same form joined by AND."""
    for part in condition.split(" AND "):
        left, _, right = part.strip().partition("=")
        field = names.get(left.strip(), left.strip().lstrip("#"))
        expected = values[right.strip()]
        if item.get(field) != expected:
            return False
    return True
