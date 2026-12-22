#!/usr/bin/env python3
"""The actions pre-commit rev stays on the workflow pin."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import actions_pin

ROOT = Path(__file__).resolve().parents[1]
OLD = "a" * 40
NEW = "b" * 40
OTHER = "c" * 40
sync = actions_pin.sync()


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

    def test_a_yaml_workflow_is_part_of_the_pin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _tree(root, NEW, NEW)
            extra = root / ".github" / "workflows" / "extra.yaml"
            extra.write_text(
                f"jobs:\n  job:\n    steps:\n      - uses: lx-software-ltd/actions/setup-python@{OLD}\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                sync.workflow_pin(root)

    def test_a_frozen_comment_is_read_and_then_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _tree(root, NEW, f"{NEW}  # frozen: v0.5.0")
            self.assertEqual(sync.actions_rev(root), NEW)
            self.assertEqual(sync.sync(root, check=True), 1)
            self.assertEqual(sync.sync(root, check=False), 0)
            text = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8")
            self.assertIn(f"rev: {NEW}\n", text)
            self.assertNotIn("frozen:", text)
            self.assertEqual(sync.sync(root, check=True), 0)

    def test_dependabot_updates_the_workflow_pin_and_the_pre_commit_rev_together(self) -> None:
        text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        blocks = text.split("\n  - package-ecosystem: ")
        github_actions = [block for block in blocks if block.startswith('"github-actions"')]
        self.assertEqual(len(github_actions), 2)
        third_party, actions_pin = github_actions
        self.assertIn('prefix: "ci"\n', third_party)
        self.assertIn("groups:\n", third_party)
        self.assertNotIn("multi-ecosystem-group:", third_party)
        self.assertIn('dependency-name: "lx-software-ltd/actions/*"\n', third_party)
        self.assertIn('multi-ecosystem-group: "actions-pin"\n', actions_pin)
        self.assertNotIn("commit-message:", actions_pin)
        self.assertIn('patterns:\n      - "lx-software-ltd/actions/*"\n', actions_pin)
        pre_commit = text.split('package-ecosystem: "pre-commit"\n', 1)[1].split("package-ecosystem:", 1)[0]
        self.assertIn("default-days: 7\n", pre_commit)
        self.assertIn('exclude:\n        - "*lx-software-ltd/actions*"\n', pre_commit)
        self.assertNotIn("frozen:", pre_commit)
        hook = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
        self.assertIn(r".github/workflows/.*\.ya?ml", hook)

    def test_dependabot_keeps_engine_boto_on_the_checked_line(self) -> None:
        text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        pip = text.split('package-ecosystem: "pip"\n', 1)[1]
        self.assertIn('directory: "/backend/lambda/engine"\n', pip)
        self.assertIn('dependency-name: "boto3"\n', pip)
        self.assertIn('dependency-name: "botocore"\n', pip)
        self.assertIn(
            'update-types: ["version-update:semver-minor", "version-update:semver-major"]\n',
            pip,
        )
        ignored = 'update-types: ["version-update:semver-minor", "version-update:semver-major"]\n'
        self.assertEqual(pip.count(ignored), 2)
