#!/usr/bin/env python3
"""Verify the M3 checkpoint: behavior and platform suites are present."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def size(rel):
    return os.path.getsize(os.path.join(ROOT, rel))


def main():
    with open(os.path.join(HERE, "checkpoint.json"),
              encoding="utf-8") as handle:
        checkpoint = json.load(handle)
    assert checkpoint["milestone_id"] == "M3"
    assert checkpoint["settled_milli"] > 0
    assert size("tests/test_dispatch_behaviors.py") > 20000
    assert size("tests/test_platform_modules.py") > 10000
    assert size("tests/test_anti_cheat.py") > 3000
    assert os.access(os.path.join(ROOT, "tests", "test.sh"), os.X_OK)
    for evidence in checkpoint["evidence"]:
        assert os.path.exists(os.path.join(ROOT, evidence)), evidence
    print("M3 checkpoint verified: behavior, platform and packaging suites")
    return 0


if __name__ == "__main__":
    sys.exit(main())
