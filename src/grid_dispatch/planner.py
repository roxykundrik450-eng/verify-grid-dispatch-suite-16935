"""Day-ahead planner, schema v1 starter.

The starter serves net load from the feeder up to its cap and never uses
the battery. It knows nothing about ramp limits, spinning reserve, the
demand-response window or the carbon cap. Evolving it without breaking
settlement or checkpoint replay is the task.
"""

from .ingest import normalize_day
from .units import interval_carbon_g, interval_cost_milli


def plan_day(day):
    day = normalize_day(day, require_full_day=False)
    config = day["config"]
    feeder = config.get("feeder_cap_wh", 0)
    soc = config.get("initial_soc_wh", 0)
    rows = []
    for row in day["intervals"]:
        net = row["load_wh"] - row["solar_wh"]
        grid = max(0, min(net, feeder))
        curtailed = max(0, net - grid)
        spill = max(0, grid - net)
        rows.append({
            "index": row["index"],
            "grid_wh": grid,
            "battery_wh": 0,
            "soc_wh": soc,
            "curtailed_wh": curtailed,
            "spill_wh": spill,
            "carbon_g": interval_carbon_g(grid, row.get("carbon_g_per_kwh", 0)),
            "cost_milli": interval_cost_milli(grid, row.get("price_milli_per_kwh", 0)),
        })
    return {
        "schema_version": 2,
        "intervals": rows,
        "curtailments": [],
        "totals": {
            "grid_wh": sum(r["grid_wh"] for r in rows),
            "carbon_g": sum(r["carbon_g"] for r in rows),
            "cost_milli": sum(r["cost_milli"] for r in rows),
            "curtailed_wh": sum(r["curtailed_wh"] for r in rows),
        },
    }


def replan(day, previous_plan=None):
    return plan_day(day)
