"""Integer unit conversions shared across the dispatch service.

Energy is watt-hours, money is milli-currency units and carbon is
grams. Per-interval cost and carbon use floor division by 1000 because
prices and intensities are quoted per kilowatt-hour, which keeps
settlement exact with no floating point anywhere in the package.
"""

INTERVALS_PER_DAY = 96
MINUTES_PER_INTERVAL = 15
WH_PER_KWH = 1000


def interval_cost_milli(grid_wh, price_milli_per_kwh):
    """Cost of one interval of grid import in milli-currency units."""
    return grid_wh * price_milli_per_kwh // 1000


def interval_carbon_g(grid_wh, carbon_g_per_kwh):
    """Carbon attributed to one interval of grid import, in grams."""
    return grid_wh * carbon_g_per_kwh // 1000


def soc_floor_wh(config):
    """Lowest permitted state of charge including spinning reserve."""
    return config["min_soc_wh"] + config["reserve_wh"]


def clamp_int(value, low, high):
    """Clamp an integer into a closed range."""
    if value < low:
        return low
    if value > high:
        return high
    return value


def ceil_div(numerator, denominator):
    """Ceiling division for nonnegative numerators."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    return -(-numerator // denominator)


def percent_bp(part, total):
    """Share of a total in basis points, zero when the total is zero."""
    if total <= 0:
        return 0
    return part * 10000 // total


def milli_to_whole(milli_value):
    """Whole currency units contained in a milli-unit amount."""
    return milli_value // 1000


def energy_balance_residual(grid_wh, battery_wh, curtailed_wh, spill_wh,
                            net_wh):
    """Zero when an interval row balances against net load."""
    return grid_wh + battery_wh + curtailed_wh - spill_wh - net_wh


def totals_for_rows(rows):
    """Column sums for plan rows, in the shape plans publish."""
    return {
        "grid_wh": sum(row["grid_wh"] for row in rows),
        "carbon_g": sum(row["carbon_g"] for row in rows),
        "cost_milli": sum(row["cost_milli"] for row in rows),
        "curtailed_wh": sum(row["curtailed_wh"] for row in rows),
    }


def interval_label(index):
    """Clock label for a quarter-hour interval index, such as 18:15."""
    minutes = index * MINUTES_PER_INTERVAL
    return "%02d:%02d" % (minutes // 60 % 24, minutes % 60)


def is_plain_int(value):
    """True for integers that are not booleans."""
    return isinstance(value, int) and not isinstance(value, bool)
