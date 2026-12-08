#!/usr/bin/env python3
"""Keep the actions pre-commit rev on the workflow pin.

Dependabot rewrites ``uses:`` lines and leaves ``.pre-commit-config.yaml``
behind. Workflow conformance requires one commit for both. This script
copies that commit into the pre-commit rev.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_USES = re.compile(r"lx-software-ltd/actions/[A-Za-z0-9_.-]+@([0-9a-f]{40})")
_REPO = re.compile(r"^[ \t]*-[ \t]*repo:\s*(\S+)\s*$")
_REV = re.compile(r"^([ \t]+)rev:\s+(\S+)[ \t]*(?:#[ \t]*(.*?))?[ \t]*$")


def _workflow_files(root: Path) -> list[Path]:
    folder = root / ".github" / "workflows"
    return sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml"))


def workflow_pin(root: Path) -> str:
    """Return the single actions commit used by the workflows."""
    pins: set[str] = set()
    for path in _workflow_files(root):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("#"):
                continue
            pins.update(_USES.findall(line))
    if len(pins) != 1:
        found = ", ".join(sorted(pins)) or "none"
        raise ValueError(f"workflows must share one actions commit, found {found}")
    return next(iter(pins))


def _repo_span(lines: list[str]) -> tuple[int, int] | None:
    starts = [index for index, line in enumerate(lines) if _REPO.match(line)]
    for position, start in enumerate(starts):
        match = _REPO.match(lines[start])
        if match is None or "lx-software-ltd/actions" not in match.group(1):
            continue
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        return start, end
    return None


def _actions_rev_line(lines: list[str]) -> re.Match[str] | None:
    span = _repo_span(lines)
    if span is None:
        raise ValueError(".pre-commit-config.yaml has no lx-software-ltd/actions repo")
    start, end = span
    for index in range(start + 1, end):
        match = _REV.match(lines[index])
        if match:
            return match
    raise ValueError(".pre-commit-config.yaml actions repo has no rev")


def actions_rev(root: Path) -> str:
    """Return the actions ``rev`` in ``.pre-commit-config.yaml``."""
    lines = (root / ".pre-commit-config.yaml").read_text(encoding="utf-8").splitlines()
    match = _actions_rev_line(lines)
    if match is None:
        raise ValueError(".pre-commit-config.yaml actions repo has no rev")
    return match.group(2)


def aligned_text(text: str, pin: str) -> str:
    """Return ``text`` with a bare actions rev set to ``pin``."""
    newline = "\n" if text.endswith("\n") else ""
    lines = text.splitlines()
    span = _repo_span(lines)
    if span is None:
        raise ValueError(".pre-commit-config.yaml has no lx-software-ltd/actions repo")
    start, end = span
    for index in range(start + 1, end):
        match = _REV.match(lines[index])
        if match is None:
            continue
        lines[index] = f"{match.group(1)}rev: {pin}"
        return "\n".join(lines) + newline
    raise ValueError(".pre-commit-config.yaml actions repo has no rev")


def _frozen(comment: str) -> bool:
    return comment.strip().startswith("frozen:")


def sync(root: Path, *, check: bool) -> int:
    """Write the workflow pin into the pre-commit rev. ``check`` only reports."""
    try:
        pin = workflow_pin(root)
        path = root / ".pre-commit-config.yaml"
        text = path.read_text(encoding="utf-8")
        match = _actions_rev_line(text.splitlines())
        updated = aligned_text(text, pin)
    except (OSError, ValueError) as exc:
        print(f"sync-actions-pin: {exc}", file=sys.stderr)
        return 1
    comment = match.group(3) or ""
    if updated == text and not _frozen(comment):
        return 0
    if check:
        if _frozen(comment):
            print(
                "sync-actions-pin: the actions rev has a # frozen: comment, "
                "which tracks a release tag. The workflow pins track main. "
                "A bare SHA tracks the default branch, the same commit.",
                file=sys.stderr,
            )
        elif match.group(2) != pin:
            print(
                f"sync-actions-pin: pre-commit rev is not the actions commit {pin}",
                file=sys.stderr,
            )
        else:
            print(
                "sync-actions-pin: the actions rev must be a bare SHA",
                file=sys.stderr,
            )
        print("sync-actions-pin: run python3 scripts/sync-actions-pin.py", file=sys.stderr)
        return 1
    path.write_text(updated, encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if any(arg not in {"--check"} for arg in args):
        print("sync-actions-pin: usage: sync-actions-pin.py [--check]", file=sys.stderr)
        return 2
    return sync(ROOT, check="--check" in args)


if __name__ == "__main__":
    raise SystemExit(main())
