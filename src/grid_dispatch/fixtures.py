"""Deterministic synthetic day generator for dispatch rehearsals.

All data is invented locally from a fixed seed. The virtual clock is
the interval index: 96 quarter-hour intervals cover one dispatch day.
No real grid, customer or weather data is used anywhere in the
package, which keeps rehearsals reproducible on any machine.
"""

import copy
import math
import random

DEFAULT_SEED = 16935

_HOURLY_LOAD_WH = [
    4300, 4100, 3950, 3900, 4050, 4500, 5200, 5800,
    6100, 6300, 6400, 6500, 6600, 6500, 6400, 6300,
    6400, 6800, 7400, 7600, 7200, 6400, 5500, 4800,
]

SCENARIO_LOAD_BP = {
    "mild": 7000,
    "standard": 10000,
    "peak": 11500,
    "heatwave": 13000,
}


def generate_day(seed=DEFAULT_SEED):
    """Return one schema v2 dispatch day with 96 intervals."""
    rng = random.Random(seed)
    intervals = []
    for index in range(96):
        hour = index // 4
        load = _HOURLY_LOAD_WH[hour] + rng.randint(-220, 220)
        if 24 < index < 80:
            bell = math.sin(math.pi * (index - 24) / 56.0)
            solar = max(0, int(5400 * bell) + rng.randint(-180, 180))
        else:
            solar = 0
        if 68 <= index < 84:
            price = 285 + rng.randint(-15, 25)
        elif index < 24:
            price = 105 + rng.randint(-8, 12)
        elif 40 <= index < 64:
            price = 150 + rng.randint(-10, 15)
        else:
            price = 190 + rng.randint(-12, 18)
        carbon = 400 + (90 if 68 <= index < 84 else 0) + rng.randint(-25, 25)
        intervals.append({
            "index": index,
            "load_wh": load,
            "solar_wh": solar,
            "price_milli_per_kwh": price,
            "carbon_g_per_kwh": carbon,
            "dr_cap_wh": None,
        })
    return {
        "schema_version": 2,
        "seed": seed,
        "config": {
            "battery_capacity_wh": 24000,
            "min_soc_wh": 2000,
            "reserve_wh": 3000,
            "initial_soc_wh": 14000,
            "max_charge_wh": 3200,
            "max_discharge_wh": 3200,
            "feeder_cap_wh": 8200,
            "ramp_wh": 2600,
            "initial_grid_wh": 4200,
            "carbon_cap_g": 205000,
            "dr_start": 72,
            "dr_end": 78,
            "dr_cap_wh": 4600,
        },
        "intervals": intervals,
    }


def generate_scenario(name, seed=DEFAULT_SEED):
    """Scale the seeded day to a named operating scenario."""
    if name not in SCENARIO_LOAD_BP:
        raise ValueError("unknown scenario %r" % (name,))
    day = generate_day(seed=seed)
    factor_bp = SCENARIO_LOAD_BP[name]
    for row in day["intervals"]:
        row["load_wh"] = row["load_wh"] * factor_bp // 10000
    day["scenario"] = name
    return day


def generate_week(seed=DEFAULT_SEED):
    """Seven seeded days for weekly rehearsal runs."""
    return [generate_day(seed=seed + offset) for offset in range(7)]


def v1_day(seed=DEFAULT_SEED):
    """The seeded day expressed in the older schema v1 shape."""
    day = generate_day(seed=seed)
    config = {
        field: day["config"][field]
        for field in ("battery_capacity_wh", "min_soc_wh",
                      "initial_soc_wh", "max_charge_wh",
                      "max_discharge_wh", "feeder_cap_wh")
    }
    intervals = [{
        "index": row["index"],
        "load_wh": row["load_wh"],
        "solar_wh": row["solar_wh"],
    } for row in day["intervals"]]
    return {"schema_version": 1, "seed": seed, "config": config,
            "intervals": intervals}


def clone_day(day):
    """Deep copy a forecast day for revision rehearsals."""
    return copy.deepcopy(day)
