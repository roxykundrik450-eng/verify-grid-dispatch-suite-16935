"""Site configuration for one microgrid dispatch day.

Configuration arrives with the forecast day and describes the battery,
the feeder connection and the operating limits for the horizon. This
module owns the field catalogue, the defaults applied when older
payloads omit newer fields, and the consistency checks operators run
before a site goes live.
"""

from .units import is_plain_int, soc_floor_wh

BATTERY_FIELDS = (
    "battery_capacity_wh",
    "min_soc_wh",
    "initial_soc_wh",
    "max_charge_wh",
    "max_discharge_wh",
)

FEEDER_FIELDS = (
    "feeder_cap_wh",
    "ramp_wh",
    "initial_grid_wh",
)

POLICY_FIELDS = (
    "reserve_wh",
    "carbon_cap_g",
    "dr_start",
    "dr_end",
    "dr_cap_wh",
)

REQUIRED_FIELDS = BATTERY_FIELDS + ("feeder_cap_wh",)

FIELD_DEFAULTS = {
    "reserve_wh": 0,
    "carbon_cap_g": 10 ** 12,
    "dr_start": -1,
    "dr_end": -1,
    "dr_cap_wh": None,
    "ramp_wh": 10 ** 9,
    "initial_grid_wh": 0,
}


def with_defaults(config):
    """Copy a config mapping and fill omitted policy fields."""
    merged = dict(config or {})
    for field, default in FIELD_DEFAULTS.items():
        merged.setdefault(field, default)
    return merged


def usable_capacity_wh(config):
    """Battery energy above the reserve floor at full charge."""
    return config["battery_capacity_wh"] - soc_floor_wh(config)


def dr_window(config):
    """Demand-response window as a half-open pair, or None."""
    start = config.get("dr_start", -1)
    end = config.get("dr_end", -1)
    if start is None or end is None or end <= start:
        return None
    return (start, end)


def config_problems(config):
    """Human readable consistency problems, empty when the site is sane."""
    problems = []
    merged = with_defaults(config)
    for field in REQUIRED_FIELDS:
        if field not in merged:
            problems.append("config missing %s" % field)
        elif not is_plain_int(merged[field]) or merged[field] < 0:
            problems.append("config.%s must be a nonnegative integer" % field)
    if problems:
        return problems
    if soc_floor_wh(merged) > merged["battery_capacity_wh"]:
        problems.append("reserve floor exceeds battery capacity")
    if not (merged["min_soc_wh"] <= merged["initial_soc_wh"]
            <= merged["battery_capacity_wh"]):
        problems.append("initial_soc_wh outside battery bounds")
    if merged["initial_grid_wh"] > merged["feeder_cap_wh"]:
        problems.append("initial_grid_wh above feeder cap")
    window = dr_window(merged)
    if window is not None and merged.get("dr_cap_wh") is None:
        problems.append("demand-response window without a cap")
    if window is not None and merged["dr_cap_wh"] is not None \
            and merged["dr_cap_wh"] > merged["feeder_cap_wh"]:
        problems.append("demand-response cap above feeder cap")
    return problems


def config_summary(config):
    """Compact operator summary of the operating envelope."""
    merged = with_defaults(config)
    return {
        "battery_capacity_wh": merged.get("battery_capacity_wh", 0),
        "reserve_floor_wh": soc_floor_wh(merged)
        if "min_soc_wh" in merged else 0,
        "usable_capacity_wh": usable_capacity_wh(merged)
        if "battery_capacity_wh" in merged else 0,
        "feeder_cap_wh": merged.get("feeder_cap_wh", 0),
        "ramp_wh": merged.get("ramp_wh", 0),
        "carbon_cap_g": merged.get("carbon_cap_g", 0),
        "dr_window": dr_window(merged),
        "dr_cap_wh": merged.get("dr_cap_wh"),
    }
