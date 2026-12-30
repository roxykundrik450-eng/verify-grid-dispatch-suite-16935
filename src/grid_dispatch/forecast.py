"""Forecast series helpers for load, solar, price and carbon.

A forecast day is a list of quarter-hour intervals. These helpers read
the series the way operations does: net load after solar, the evening
peak, price spread across the day, and the effect of a revised
forecast arriving after the first plan was published.
"""

import copy


def net_load_wh(row):
    """Load that remains after local solar generation."""
    return row["load_wh"] - row["solar_wh"]


def net_series(day):
    """Net load for every interval in index order."""
    rows = sorted(day["intervals"], key=lambda row: row["index"])
    return [net_load_wh(row) for row in rows]


def positive_net_total(day):
    """Total energy the feeder and battery must supply together."""
    return sum(max(0, net) for net in net_series(day))


def solar_total_wh(day):
    """Forecast solar generation across the horizon."""
    return sum(row["solar_wh"] for row in day["intervals"])


def load_total_wh(day):
    """Forecast gross load across the horizon."""
    return sum(row["load_wh"] for row in day["intervals"])


def peak_interval(day):
    """Interval with the highest net load, earliest on ties."""
    best = None
    for row in day["intervals"]:
        if best is None or net_load_wh(row) > net_load_wh(best):
            best = row
    return dict(best) if best is not None else None


def price_quantiles(day):
    """Quartile prices used by operators to spot cheap charge windows."""
    prices = sorted(row["price_milli_per_kwh"] for row in day["intervals"])
    if not prices:
        return {"min": 0, "q1": 0, "median": 0, "q3": 0, "max": 0}

    def at(fraction):
        position = min(len(prices) - 1, int(fraction * len(prices)))
        return prices[position]

    return {
        "min": prices[0],
        "q1": at(0.25),
        "median": at(0.5),
        "q3": at(0.75),
        "max": prices[-1],
    }


def carbon_intensity_range(day):
    """Lowest and highest grid carbon intensity in the forecast."""
    values = [row["carbon_g_per_kwh"] for row in day["intervals"]]
    if not values:
        return (0, 0)
    return (min(values), max(values))


def apply_revision(day, start, end, load_delta_wh):
    """Return a revised copy with load shifted over a half-open range."""
    revised = copy.deepcopy(day)
    for row in revised["intervals"]:
        if start <= row["index"] < end:
            row["load_wh"] = max(0, row["load_wh"] + load_delta_wh)
    return revised


def summarize_forecast(day):
    """One-screen forecast summary for the operations console."""
    peak = peak_interval(day)
    low_carbon, high_carbon = carbon_intensity_range(day)
    return {
        "intervals": len(day["intervals"]),
        "load_wh": load_total_wh(day),
        "solar_wh": solar_total_wh(day),
        "positive_net_wh": positive_net_total(day),
        "peak_index": peak["index"] if peak else None,
        "peak_net_wh": net_load_wh(peak) if peak else 0,
        "price_milli_per_kwh": price_quantiles(day),
        "carbon_g_per_kwh_min": low_carbon,
        "carbon_g_per_kwh_max": high_carbon,
    }
