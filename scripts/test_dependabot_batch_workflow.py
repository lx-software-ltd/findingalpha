#!/usr/bin/env python3
"""Routine Dependabot updates open as one batch pull request."""

from __future__ import annotations

import unittest
from pathlib import Path

import actions_pin

ROOT = Path(__file__).resolve().parents[1]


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
        pin = actions_pin.actions_rev(ROOT)
        self.assertRegex(
            text,
            rf"uses: lx-software-ltd/actions/dependabot-batch@{pin} # main \d{{4}}-\d{{2}}-\d{{2}}\n",
        )
        self.assertIn("mode: open\n", text)
        self.assertIn("start-gates: dispatch\n", text)
        self.assertNotIn("actions/checkout@", text)
        self.assertNotIn("mode: land", text)
