"""Independent plan checker for the dispatch service.

The checker recomputes the plan from the forecast day instead of
trusting planner arithmetic: interval order, feeder rating, energy
balance, state of charge evolution, charge and discharge limits,
integer cost and carbon values, totals and curtailment records.
Violations carry stable codes with the interval index attached.
"""

from .ingest import normalize_day
from .units import interval_carbon_g, interval_cost_milli

_ROW_FIELDS = ("index", "grid_wh", "battery_wh", "soc_wh",
               "curtailed_wh", "spill_wh", "carbon_g", "cost_milli")


def _row_is_well_formed(row):
    if not isinstance(row, dict):
        return False
    for field in _ROW_FIELDS:
        value = row.get(field)
        if isinstance(value, bool) or not isinstance(value, int):
            return False
    return True


def validate_plan(day, plan):
    """Return violation codes for a plan, empty when the plan is valid."""
    day = normalize_day(day, require_full_day=False)
    config = day["config"]
    violations = []
    if not isinstance(plan, dict):
        return ["plan_not_mapping"]
    if plan.get("schema_version") != 2:
        violations.append("schema_version:%r" % (plan.get("schema_version"),))
    rows = plan.get("intervals")
    if not isinstance(rows, list):
        return violations + ["intervals_not_list"]
    if len(rows) != len(day["intervals"]):
        violations.append("interval_count:%d" % len(rows))
    soc_wh = config["initial_soc_wh"]
    for position, row in enumerate(rows):
        if position >= len(day["intervals"]):
            break
        source = day["intervals"][position]
        index = source["index"]
        if not _row_is_well_formed(row):
            violations.append("row_fields:%d" % index)
            continue
        if row["index"] != index:
            violations.append("index_order:%d" % index)
        grid_wh = row["grid_wh"]
        battery_wh = row["battery_wh"]
        if grid_wh < 0:
            violations.append("grid_negative:%d" % index)
        if grid_wh > config["feeder_cap_wh"]:
            violations.append("feeder_cap:%d" % index)
        if battery_wh > config["max_discharge_wh"]:
            violations.append("discharge_limit:%d" % index)
        if battery_wh < -config["max_charge_wh"]:
            violations.append("charge_limit:%d" % index)
        soc_wh = soc_wh - battery_wh
        if row["soc_wh"] != soc_wh:
            violations.append("soc_evolution:%d" % index)
        if soc_wh > config["battery_capacity_wh"]:
            violations.append("soc_capacity:%d" % index)
        net_wh = source["load_wh"] - source["solar_wh"]
        if grid_wh + battery_wh + row["curtailed_wh"] \
                - row["spill_wh"] != net_wh:
            violations.append("energy_balance:%d" % index)
        if row["curtailed_wh"] < 0 or row["spill_wh"] < 0:
            violations.append("negative_flow:%d" % index)
        if row["curtailed_wh"] > 0 and row["spill_wh"] > 0:
            violations.append("curtail_and_spill:%d" % index)
        if row["carbon_g"] != interval_carbon_g(
                grid_wh, source["carbon_g_per_kwh"]):
            violations.append("carbon_value:%d" % index)
        if row["cost_milli"] != interval_cost_milli(
                grid_wh, source["price_milli_per_kwh"]):
            violations.append("cost_value:%d" % index)
    totals = plan.get("totals", {})
    for key in ("grid_wh", "carbon_g", "cost_milli", "curtailed_wh"):
        if totals.get(key) != sum(row.get(key, 0) for row in rows
                                  if isinstance(row, dict)):
            violations.append("totals_mismatch:%s" % key)
    expected = [(row["index"], row["curtailed_wh"]) for row in rows
                if isinstance(row, dict) and row.get("curtailed_wh", 0) > 0]
    records = plan.get("curtailments")
    if not isinstance(records, list):
        violations.append("curtailment_records_missing")
    else:
        actual = [(record.get("index"), record.get("curtailed_wh"))
                  for record in records if isinstance(record, dict)]
        if actual != expected:
            violations.append("curtailment_records_mismatch")
        for record in records:
            if not isinstance(record, dict) or not record.get("reason"):
                violations.append("curtailment_reason_missing")
    return violations
