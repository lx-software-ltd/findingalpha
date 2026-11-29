"""The committee contract. Shared constants stay in ``contracts/committee.json``."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any


def _path() -> Path:
    bundled = Path(__file__).resolve().parent / "contracts" / "committee.json"
    if bundled.exists():
        return bundled
    return Path(__file__).resolve().parents[3] / "contracts" / "committee.json"


@cache
def load() -> dict[str, Any]:
    payload = json.loads(_path().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("committee contract must be an object")
    return payload
