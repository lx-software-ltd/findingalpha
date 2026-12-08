#!/usr/bin/env python3
"""The actions pre-commit rev stays on the workflow pin."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = "a" * 40
NEW = "b" * 40
OTHER = "c" * 40


def _load():
    path = Path(__file__).resolve().parent / "sync-actions-pin.py"
    spec = importlib.util.spec_from_file_location("sync_actions_pin", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sync = _load()


def _tree(root: Path, pin: str, rev: str) -> None:
    workflow = root / ".github" / "workflows"
    workflow.mkdir(parents=True)
    (workflow / "lint.yml").write_text(
        "\n".join(
            [
                "jobs:",
                "  lint:",
                "    steps:",
                f"      - uses: lx-software-ltd/actions/setup-node@{pin} # main 2026-12-02",
                "      - uses: actions/checkout@" + ("d" * 40) + " # v7.0.1",
                f"      # uses: lx-software-ltd/actions/setup-node@{OTHER}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (root / ".pre-commit-config.yaml").write_text(
        "\n".join(
            [
                "repos:",
                "  - repo: https://github.com/pre-commit/pre-commit-hooks",
                "    rev: v6.0.0",
                "  - repo: https://github.com/lx-software-ltd/actions",
                f"    rev: {rev}",
                "    hooks:",
                "      - id: check-pii",
                "",
            ]
        ),
        encoding="utf-8",
    )


class SyncActionsPinTest(unittest.TestCase):
    def test_repository_pin_matches_pre_commit(self) -> None:
        self.assertEqual(sync.sync(ROOT, check=True), 0)
        self.assertEqual(sync.actions_rev(ROOT), sync.workflow_pin(ROOT))

    def test_check_reports_a_stale_rev_and_sync_updates_only_that_rev(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _tree(root, NEW, OLD)
            self.assertEqual(sync.sync(root, check=True), 1)
            self.assertEqual(sync.actions_rev(root), OLD)
            self.assertEqual(sync.sync(root, check=False), 0)
            text = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
            self.assertIn(f"rev: {NEW}", text)
            self.assertIn("rev: v6.0.0", text)
            self.assertNotIn(OLD, text)
            self.assertEqual(sync.sync(root, check=True), 0)

    def test_two_workflow_pins_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _tree(root, NEW, NEW)
            path = root / ".github" / "workflows" / "lint.yml"
            path.write_text(
                path.read_text(encoding="utf-8")
                + f"      - uses: lx-software-ltd/actions/setup-python@{OLD} # main 2026-12-02\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                sync.workflow_pin(root)
            self.assertEqual(sync.sync(root, check=True), 1)

    def test_dependabot_updates_the_workflow_pin_and_the_pre_commit_rev_together(self) -> None:
        text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        self.assertIn("multi-ecosystem-groups:\n  actions-pin:\n", text)
        group = text.split("multi-ecosystem-groups:\n", 1)[1].split("updates:", 1)[0]
        self.assertIn("commit-message:\n", group)
        self.assertIn('prefix: "ci"\n', group)
        actions = text.split('package-ecosystem: "github-actions"\n', 1)[1].split("package-ecosystem:", 1)[0]
        self.assertNotIn("commit-message:", actions)
        pre_commit = text.split('package-ecosystem: "pre-commit"\n', 1)[1].split("package-ecosystem:", 1)[0]
        self.assertIn("cooldown:\n", pre_commit)
        self.assertIn("default-days: 7\n", pre_commit)
        self.assertIn('exclude:\n        - "*lx-software-ltd/actions*"\n', pre_commit)
        self.assertIn('patterns:\n      - "*lx-software-ltd/actions*"\n', pre_commit)
        self.assertEqual(text.count('multi-ecosystem-group: "actions-pin"\n'), 2)
        self.assertIn('exclude-patterns:\n          - "lx-software-ltd/actions/*"\n', text)
