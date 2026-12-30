#!/usr/bin/env python3
"""Verify the M2 checkpoint: two distinct v2 implementations ship."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def main():
    with open(os.path.join(HERE, "checkpoint.json"),
              encoding="utf-8") as handle:
        checkpoint = json.load(handle)
    assert checkpoint["milestone_id"] == "M2"
    assert checkpoint["schema_version"] == 2
    assert checkpoint["interval_index"] == 72
    reference = read("solution/reference.patch")
    alternative = read("solution/alt_impl.patch")
    assert len(reference) > 10000
    assert len(alternative) > 10000
    assert reference != alternative
    for patch in (reference, alternative):
        assert "src/grid_dispatch/planner.py" in patch
        assert "src/grid_dispatch/ingest.py" in patch
    solve = read("solution/solve.sh")
    assert "reference.patch" in solve
    assert "alt_impl.patch" in solve
    print("M2 checkpoint verified: reference and alternative patches distinct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
