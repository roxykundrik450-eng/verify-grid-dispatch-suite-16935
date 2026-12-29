"""Independent plan checker, schema v1 starter.

Only feeder capacity and interval count are checked so far. The evolved
checker must prove every constraint the planner claims to respect.
"""

from .ingest import normalize_day


def validate_plan(day, plan):
    day = normalize_day(day, require_full_day=False)
    violations = []
    rows = plan.get("intervals", [])
    if len(rows) != len(day["intervals"]):
        violations.append("interval_count:%d" % len(rows))
    feeder = day["config"].get("feeder_cap_wh", 0)
    for row in rows:
        if row.get("grid_wh", 0) > feeder:
            violations.append("feeder_cap:%d" % row.get("index", -1))
    return violations
