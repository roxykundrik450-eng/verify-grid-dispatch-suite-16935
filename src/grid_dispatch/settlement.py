"""Settlement export, schema v1 starter.

The starter trusts the plan totals. The evolved settlement must recompute
every interval in integer units and refuse a plan that does not reconcile.
"""


def settle(day, plan):
    totals = plan.get("totals", {})
    return {
        "schema_version": 2,
        "grid_wh": totals.get("grid_wh", 0),
        "carbon_g": totals.get("carbon_g", 0),
        "cost_milli": totals.get("cost_milli", 0),
        "curtailed_wh": totals.get("curtailed_wh", 0),
        "balanced": True,
        "difference_milli": 0,
        "lines": [],
    }
