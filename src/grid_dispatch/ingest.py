"""Forecast ingestion, schema v1.

Starter state before the evolution: intervals are sorted and passed
through. Schema v2 fields (demand-response caps, carbon intensity) and
strict validation are part of the task, see instruction.md.
"""


def normalize_day(raw, require_full_day=True):
    if not isinstance(raw, dict):
        raise ValueError("day must be a mapping")
    intervals = sorted(raw.get("intervals", []), key=lambda row: row.get("index", 0))
    if require_full_day and len(intervals) != 96:
        raise ValueError("full day must have 96 intervals")
    return {
        "schema_version": raw.get("schema_version", 1),
        "seed": raw.get("seed"),
        "config": dict(raw.get("config", {})),
        "intervals": [dict(row) for row in intervals],
    }
