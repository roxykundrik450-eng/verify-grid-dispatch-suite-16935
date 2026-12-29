"""Integer unit conversions shared by planner, checker and settlement.

Energy is watt-hours. Money is milli-currency units. Carbon is grams.
Per-interval cost and carbon use floor division so settlement reconciles
exactly with no floating point anywhere in the package.
"""


def interval_cost_milli(grid_wh, price_milli_per_kwh):
    return grid_wh * price_milli_per_kwh // 1000


def interval_carbon_g(grid_wh, carbon_g_per_kwh):
    return grid_wh * carbon_g_per_kwh // 1000


def soc_floor_wh(config):
    return config["min_soc_wh"] + config["reserve_wh"]
