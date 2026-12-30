"""Day-ahead planner for the feeder dispatch service.

The planner walks the 96 quarter-hour intervals in order. Net load is
served from the feeder up to the connection rating, solar surplus
charges the battery for later use, and any load the feeder cannot
carry is recorded in the curtailment ledger with the feeder named as
the binding limit. Planning is a pure function of the forecast day,
so replanning a revision is deterministic.
"""

from .curtailment import CurtailmentLedger
from .forecast import net_load_wh
from .ingest import normalize_day
from .units import interval_carbon_g, interval_cost_milli, totals_for_rows


def _solar_charge_wh(net_wh, soc_wh, config):
    """Battery charging taken from solar surplus in one interval."""
    if net_wh >= 0:
        return 0
    headroom = config["battery_capacity_wh"] - soc_wh
    return -max(0, min(-net_wh, config["max_charge_wh"], headroom))


def plan_day(day):
    """Build the dispatch plan for one forecast day."""
    day = normalize_day(day, require_full_day=False)
    config = day["config"]
    feeder_cap = config["feeder_cap_wh"]
    soc_wh = config["initial_soc_wh"]
    ledger = CurtailmentLedger()
    rows = []
    for row in day["intervals"]:
        net_wh = net_load_wh(row)
        battery_wh = _solar_charge_wh(net_wh, soc_wh, config)
        grid_wh = max(0, min(net_wh - battery_wh, feeder_cap))
        curtailed_wh = max(0, net_wh - grid_wh - battery_wh)
        spill_wh = max(0, grid_wh + battery_wh - net_wh)
        soc_wh = soc_wh - battery_wh
        ledger.add(row["index"], curtailed_wh, "feeder_cap")
        rows.append({
            "index": row["index"],
            "grid_wh": grid_wh,
            "battery_wh": battery_wh,
            "soc_wh": soc_wh,
            "curtailed_wh": curtailed_wh,
            "spill_wh": spill_wh,
            "carbon_g": interval_carbon_g(grid_wh,
                                          row["carbon_g_per_kwh"]),
            "cost_milli": interval_cost_milli(
                grid_wh, row["price_milli_per_kwh"]),
        })
    return {
        "schema_version": 2,
        "intervals": rows,
        "curtailments": ledger.records(),
        "totals": totals_for_rows(rows),
    }


def replan(day, previous_plan=None):
    """Replan after a forecast revision arrives."""
    return plan_day(day)
