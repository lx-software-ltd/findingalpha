#!/usr/bin/env python3
"""Routine Dependabot updates open as one batch pull request."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _actions_rev() -> str:
    path = Path(__file__).resolve().parent / "sync-actions-pin.py"
    spec = importlib.util.spec_from_file_location("sync_actions_pin", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.actions_rev(ROOT)


class DependabotBatchWorkflowTest(unittest.TestCase):
    def test_workflow_opens_one_batch(self) -> None:
        text = (ROOT / ".github" / "workflows" / "dependabot-batch.yml").read_text(encoding="utf-8")
        self.assertIn("name: Dependabot Batch\n", text)
        self.assertIn("workflow_dispatch:\n", text)
        self.assertIn('cron: "15 */2 * * 1-5"', text)
        self.assertIn("permissions:\n  contents: read\n", text)
        self.assertIn("group: dependabot-batch\n", text)
        self.assertIn("cancel-in-progress: false\n", text)
        self.assertIn("runs-on: ubuntu-26.04\n", text)
        self.assertIn("actions: write\n", text)
        self.assertIn("checks: read\n", text)
        self.assertIn("contents: write\n", text)
        self.assertIn("pull-requests: write\n", text)
        pin = _actions_rev()
        self.assertRegex(
            text,
            rf"uses: lx-software-ltd/actions/dependabot-batch@{pin} # main \d{{4}}-\d{{2}}-\d{{2}}\n",
        )
        self.assertIn("mode: open\n", text)
        self.assertIn("start-gates: dispatch\n", text)
        self.assertNotIn("actions/checkout@", text)
        self.assertNotIn("mode: land", text)
