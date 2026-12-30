#!/usr/bin/env python3
"""Verify the M1 checkpoint: seeded fixture and v1 snapshot integrity."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return json.load(handle)


def main():
    checkpoint = load("checkpoints/m1/checkpoint.json")
    assert checkpoint["milestone_id"] == "M1"
    assert checkpoint["schema_version"] == 1
    assert checkpoint["soc_wh"] == 14000
    assert checkpoint["interval_index"] == 0
    day = load("environment/fixtures/day_seed_16935.json")
    assert len(day["intervals"]) == 96
    assert [row["index"] for row in day["intervals"]] == list(range(96))
    assert day["config"]["dr_start"] == 72
    assert day["config"]["dr_end"] == 78
    for evidence in checkpoint["evidence"]:
        assert os.path.exists(os.path.join(ROOT, evidence)), evidence
    print("M1 checkpoint verified: fixture 96 intervals, v1 snapshot intact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
