"""The copied mail kit stays a byte-for-byte match of the nine upstream files."""

from __future__ import annotations

import hashlib
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent / "mail_kit"
CHECKSUM = Path(__file__).resolve().parent / "mail_kit.sha256"
FILES = (
    "__init__.py",
    "brands.py",
    "build.py",
    "layout.py",
    "model.py",
    "render.py",
    "send.py",
    "subjects.py",
    "textutil.py",
)


def kit_digest() -> str:
    hashed = hashlib.sha256()
    for name in FILES:
        data = (KIT / name).read_bytes()
        hashed.update(f"{name}\n{len(data)}\n".encode())
        hashed.update(data)
    return hashed.hexdigest()


class MailKitCopyTest(unittest.TestCase):
    def test_the_nine_copied_files_match_the_stored_checksum(self) -> None:
        present = tuple(sorted(path.name for path in KIT.glob("*.py")))
        self.assertEqual(present, FILES)
        stored = CHECKSUM.read_text(encoding="utf-8").strip()
        self.assertEqual(kit_digest(), stored)
        self.assertEqual(len(stored), 64)


if __name__ == "__main__":
    unittest.main()
