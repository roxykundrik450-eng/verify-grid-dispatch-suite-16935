"""Plan quality metrics for operators comparing dispatch outcomes.

Metrics read a finished plan and its forecast day. They never feed
back into planning decisions, which keeps the report honest when two
candidate plans for the same day are compared side by side.
"""

from .curtailment import ledger_from_records
from .demand_response import cap_for_interval
from .feeder import feeder_summary
from .forecast import load_total_wh, solar_total_wh
from .storage import degradation_report
from .units import percent_bp, soc_floor_wh


def plan_metrics(day, plan):
    """Headline quality numbers for one dispatch plan."""
    config = day["config"]
    rows = plan["intervals"]
    totals = plan["totals"]
    ledger = ledger_from_records(plan.get("curtailments", []))
    dr_rows = [row for source, row in zip(day["intervals"], rows)
               if cap_for_interval(config, source) is not None]
    served_wh = load_total_wh(day) - totals["curtailed_wh"]
    return {
        "intervals": len(rows),
        "grid_wh": totals["grid_wh"],
        "carbon_g": totals["carbon_g"],
        "cost_milli": totals["cost_milli"],
        "curtailed_wh": totals["curtailed_wh"],
        "curtailment_by_reason": ledger.by_reason(),
        "spill_wh": sum(row["spill_wh"] for row in rows),
        "solar_wh": solar_total_wh(day),
        "served_bp": percent_bp(served_wh, load_total_wh(day)),
        "soc_min_wh": min((row["soc_wh"] for row in rows), default=0),
        "soc_max_wh": max((row["soc_wh"] for row in rows), default=0),
        "reserve_floor_wh": soc_floor_wh(config),
        "dr_peak_grid_wh": max((row["grid_wh"] for row in dr_rows),
                               default=0),
        "feeder": feeder_summary(rows, config),
        "battery": degradation_report(rows, config),
    }


def compare_plans(day, first, second):
    """Metric deltas from the first plan to the second plan."""
    before = plan_metrics(day, first)
    after = plan_metrics(day, second)
    keys = ("grid_wh", "carbon_g", "cost_milli", "curtailed_wh",
            "spill_wh", "served_bp", "soc_min_wh", "dr_peak_grid_wh")
    return {key: after[key] - before[key] for key in keys}
