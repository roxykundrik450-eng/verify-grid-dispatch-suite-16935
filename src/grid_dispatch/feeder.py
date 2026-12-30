"""Feeder connection limits, ramp reachability and loading reports.

Grid import is bounded three ways at once: the feeder rating, any
tighter demand-response cap in force, and the ramp limit that ties
each interval to the import level of the interval before it. The
reachability helpers look ahead so a tight cap later in the day does
not become unreachable when it arrives.
"""

from .units import percent_bp


def effective_cap_wh(config, dr_cap_wh):
    """Tightest import cap in force for one interval."""
    cap = config["feeder_cap_wh"]
    if dr_cap_wh is not None:
        cap = min(cap, dr_cap_wh)
    return cap


def ramp_bounds_wh(previous_grid_wh, ramp_wh, cap_wh):
    """Lowest and highest import reachable in the next interval."""
    low = max(0, previous_grid_wh - ramp_wh)
    high = min(cap_wh, previous_grid_wh + ramp_wh)
    return (low, high)


def reachable_ceiling_wh(caps, position, ramp_wh):
    """Highest import now that still reaches every later cap in time."""
    ceiling = caps[position]
    for ahead in range(position + 1, len(caps)):
        reachable = caps[ahead] + ramp_wh * (ahead - position)
        if reachable < ceiling:
            ceiling = reachable
    return ceiling


def loading_bp(grid_wh, cap_wh):
    """Feeder loading in basis points of the connection rating."""
    return percent_bp(grid_wh, cap_wh)


def headroom_wh(grid_wh, cap_wh):
    """Unused feeder capacity in one interval."""
    return max(0, cap_wh - grid_wh)


def ramp_violations(rows, config):
    """Interval indices where import moved faster than the ramp limit."""
    bad = []
    previous = config["initial_grid_wh"]
    for row in rows:
        if abs(row["grid_wh"] - previous) > config["ramp_wh"]:
            bad.append(row["index"])
        previous = row["grid_wh"]
    return bad


def feeder_summary(rows, config):
    """Peak loading and ramp behaviour for a finished plan."""
    cap = config["feeder_cap_wh"]
    peak = max((row["grid_wh"] for row in rows), default=0)
    moves = []
    previous = config["initial_grid_wh"]
    for row in rows:
        moves.append(abs(row["grid_wh"] - previous))
        previous = row["grid_wh"]
    return {
        "feeder_cap_wh": cap,
        "peak_grid_wh": peak,
        "peak_loading_bp": loading_bp(peak, cap),
        "min_headroom_wh": headroom_wh(peak, cap),
        "largest_ramp_move_wh": max(moves, default=0),
        "ramp_limit_wh": config["ramp_wh"],
        "intervals_at_cap": sum(1 for row in rows
                                if row["grid_wh"] >= cap),
    }
