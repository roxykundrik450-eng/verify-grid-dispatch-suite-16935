"""Demand-response events that tighten the feeder cap mid-horizon.

An event is a half-open window of interval indices with its own import
cap. A per-interval cap on a forecast row overrides the window cap for
that interval, which is how operations models a stepped event.
"""

from .config import dr_window
from .forecast import net_load_wh


def window_contains(config, index):
    """True when an interval index falls inside the event window."""
    window = dr_window(config)
    if window is None:
        return False
    start, end = window
    return start <= index < end


def cap_for_interval(config, row):
    """Effective demand-response cap for one interval, or None."""
    if row.get("dr_cap_wh") is not None:
        return row["dr_cap_wh"]
    if config["dr_start"] <= row["index"] < config["dr_end"]:
        return config["dr_cap_wh"]
    return None


def intervals_in_window(day):
    """Forecast rows covered by the configured event window."""
    return [row for row in day["intervals"]
            if window_contains(day["config"], row["index"])]


def future_need_wh(day, position):
    """Battery energy needed to cover capped intervals from a position."""
    need = 0
    config = day["config"]
    for row in day["intervals"][position:]:
        cap = cap_for_interval(config, row)
        if cap is not None:
            need += max(0, net_load_wh(row) - cap)
    return need


def event_summary(day):
    """Operator summary of the demand-response event, if one is set."""
    config = day["config"]
    window = dr_window(config)
    if window is None:
        return {"active": False, "window": None, "cap_wh": None,
                "intervals": 0, "need_wh": 0}
    rows = intervals_in_window(day)
    return {
        "active": True,
        "window": window,
        "cap_wh": config.get("dr_cap_wh"),
        "intervals": len(rows),
        "need_wh": sum(max(0, net_load_wh(row) - config["dr_cap_wh"])
                       for row in rows),
        "peak_net_wh": max((net_load_wh(row) for row in rows), default=0),
    }
