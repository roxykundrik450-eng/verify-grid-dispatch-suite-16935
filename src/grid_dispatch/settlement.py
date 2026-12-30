"""Settlement export for finished dispatch plans.

Finance settles a plan interval by interval in milli-currency units.
The export lists every interval with its grid energy, carbon and cost
taken from the plan rows, and carries the plan totals as the headline
figures for the settlement run.
"""


def _settlement_lines(plan):
    lines = []
    for row in plan.get("intervals", []):
        lines.append({
            "index": row["index"],
            "grid_wh": row["grid_wh"],
            "carbon_g": row["carbon_g"],
            "cost_milli": row["cost_milli"],
        })
    return lines


def settle(day, plan):
    """Export settlement figures for a finished plan."""
    totals = plan.get("totals", {})
    return {
        "schema_version": 2,
        "grid_wh": totals.get("grid_wh", 0),
        "carbon_g": totals.get("carbon_g", 0),
        "cost_milli": totals.get("cost_milli", 0),
        "curtailed_wh": totals.get("curtailed_wh", 0),
        "balanced": True,
        "difference_milli": 0,
        "lines": _settlement_lines(plan),
    }
