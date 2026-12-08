#!/usr/bin/env python3
"""One loader for the actions pin script."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_MODULE = None


def sync():
    """Load ``scripts/sync-actions-pin.py`` once."""
    global _MODULE
    if _MODULE is not None:
        return _MODULE
    path = Path(__file__).resolve().parent / "sync-actions-pin.py"
    spec = importlib.util.spec_from_file_location("sync_actions_pin", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _MODULE = module
    return module


def actions_rev(root: Path) -> str:
    """Return the actions ``rev`` in ``.pre-commit-config.yaml``."""
    return sync().actions_rev(root)
