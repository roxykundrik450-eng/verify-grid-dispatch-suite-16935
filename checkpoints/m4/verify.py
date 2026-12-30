#!/usr/bin/env python3
"""Verify the M4 checkpoint: packaging, compose topology and evidence."""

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
    assert checkpoint["milestone_id"] == "M4"
    compose = read("docker-compose.yml")
    assert "postgres:16.4-alpine" in compose
    assert "redis:7.2-alpine" in compose
    assert "internal: true" in compose
    assert "healthcheck" in compose
    dockerfile = read("Dockerfile")
    assert "python:3.12.8-slim-bookworm" in dockerfile
    for forbidden in ("COPY tests", "COPY solution",
                      "COPY checkpoints", "COPY verification"):
        assert forbidden not in dockerfile
    for script in ("001_schema.sql", "002_seed.sql", "003_views.sql"):
        assert os.path.exists(os.path.join(ROOT, "db", "init", script))
    dag = json.loads(read("milestones/DAG.json"))
    assert [node["checkpoint"] for node in dag["milestones"]] == [
        "checkpoints/m1", "checkpoints/m2",
        "checkpoints/m3", "checkpoints/m4"]
    print("M4 checkpoint verified: compose topology and packaging evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
