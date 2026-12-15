"""AdminApiFn and EngineFn bundle a boto3 that can call a managed knowledge base.

The pins stay exact and equal. They stay on the 1.44 line at or above
1.44.3, the release whose knowledge-base shapes were checked on
17 November 2026. A later patch on that line is the same contract, so
Dependabot can bump it without a new expected version in this file.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

# boto3 1.44.x accepts botocore on that minor line up to, and not
# including, 1.45. 1.44.3 is the checked floor.
_LINE = (1, 44)
_FLOOR = (1, 44, 3)
_EXACT = re.compile(r"^(boto3|botocore)==(\d+)\.(\d+)\.(\d+)$")


def pinned_release(text: str) -> tuple[int, int, int]:
    """Return the shared release, or raise ValueError when the pins leave the contract."""
    pins = [line.split("#", 1)[0].strip() for line in text.splitlines() if line.split("#", 1)[0].strip()]
    parsed: list[re.Match[str]] = []
    for pin in pins:
        match = _EXACT.fullmatch(pin)
        if match is None:
            raise ValueError(f"expected exact boto3 and botocore pins, got {pins}")
        parsed.append(match)
    if len(parsed) != 2:
        raise ValueError(f"expected exact boto3 and botocore pins, got {pins}")
    names = [match.group(1) for match in parsed]
    versions = [(int(match.group(2)), int(match.group(3)), int(match.group(4))) for match in parsed]
    if names != ["boto3", "botocore"] or versions[0] != versions[1]:
        raise ValueError(f"boto3 and botocore must be the same release in that order, got {names} {versions}")
    version = versions[0]
    if version[:2] != _LINE or version < _FLOOR:
        raise ValueError(f"release {version} is outside the checked 1.44 line from {_FLOOR}")
    return version


def _sample(patch: int) -> str:
    return f"# checked floor 1.44.3\nboto3==1.44.{patch}\nbotocore==1.44.{patch}\n"


class Boto3PinTest(unittest.TestCase):
    def test_engine_requirements_stay_on_the_checked_boto3_line(self) -> None:
        text = (Path(__file__).resolve().parent / "requirements.txt").read_text()
        release = pinned_release(text)
        self.assertEqual(release[:2], _LINE)
        self.assertGreaterEqual(release, _FLOOR)

    def test_a_later_patch_on_the_same_line_stays_accepted(self) -> None:
        self.assertEqual(pinned_release(_sample(99)), (1, 44, 99))

    def test_pins_must_be_exact_equal_and_inside_the_checked_line(self) -> None:
        rejected = (
            _sample(2),
            "boto3==1.45.0\nbotocore==1.45.0\n",
            "boto3==1.44.20\nbotocore==1.44.19\n",
            "boto3>=1.44.20\nbotocore==1.44.20\n",
            "boto3==1.44.20\nbotocore==1.44.20\nrequests==2.0.0\n",
            "botocore==1.44.20\nboto3==1.44.20\n",
        )
        for text in rejected:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    pinned_release(text)


if __name__ == "__main__":
    unittest.main()
