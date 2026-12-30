"""Battery state, reserve headroom and degradation accounting.

The planner moves energy in whole watt-hours. Positive battery energy
means discharge into the site, negative means charging. State of
charge is tracked exactly, while throughput based wear is reported as
an accounting estimate for maintenance planning.
"""

from .errors import StorageError
from .units import clamp_int, percent_bp, soc_floor_wh

FADE_BP_PER_1000_CYCLES = 180


class BatteryState:
    """Mutable state of charge with physical charge and discharge caps."""

    def __init__(self, config, soc_wh=None):
        self.capacity_wh = config["battery_capacity_wh"]
        self.floor_wh = soc_floor_wh(config)
        self.max_charge_wh = config["max_charge_wh"]
        self.max_discharge_wh = config["max_discharge_wh"]
        self.soc_wh = config["initial_soc_wh"] if soc_wh is None else soc_wh
        self.throughput_wh = 0
        if not 0 <= self.soc_wh <= self.capacity_wh:
            raise StorageError("state of charge outside battery capacity")

    @property
    def headroom_wh(self):
        """Energy that can still be absorbed before the battery is full."""
        return self.capacity_wh - self.soc_wh

    @property
    def available_discharge_wh(self):
        """Energy that can leave without touching the reserve floor."""
        return max(0, self.soc_wh - self.floor_wh)

    def charge(self, amount_wh):
        """Charge up to the requested amount and return what was taken."""
        taken = clamp_int(amount_wh, 0,
                          min(self.max_charge_wh, self.headroom_wh))
        self.soc_wh += taken
        self.throughput_wh += taken
        return taken

    def discharge(self, amount_wh):
        """Discharge up to the requested amount above the reserve floor."""
        given = clamp_int(
            amount_wh, 0,
            min(self.max_discharge_wh, self.available_discharge_wh))
        self.soc_wh -= given
        self.throughput_wh += given
        return given

    def apply(self, battery_wh):
        """Apply a signed plan row and return the end state of charge."""
        self.soc_wh = self.soc_wh - battery_wh
        self.throughput_wh += abs(battery_wh)
        return self.soc_wh

    def snapshot(self):
        """JSON friendly view of the battery at this moment."""
        return {
            "soc_wh": self.soc_wh,
            "capacity_wh": self.capacity_wh,
            "floor_wh": self.floor_wh,
            "headroom_wh": self.headroom_wh,
            "available_discharge_wh": self.available_discharge_wh,
            "throughput_wh": self.throughput_wh,
            "soc_bp": percent_bp(self.soc_wh, self.capacity_wh),
        }


def ramp_limited_battery(previous_battery_wh, desired_wh, ramp_wh):
    """Limit how fast battery output can swing between intervals."""
    if ramp_wh is None:
        return desired_wh
    return clamp_int(desired_wh, previous_battery_wh - ramp_wh,
                     previous_battery_wh + ramp_wh)


def throughput_wh(rows):
    """Total charged plus discharged energy across plan rows."""
    return sum(abs(row["battery_wh"]) for row in rows)


def equivalent_full_cycles_milli(throughput, capacity_wh):
    """Equivalent full cycles in milli-cycles for a throughput total."""
    if capacity_wh <= 0:
        return 0
    return throughput * 1000 // (2 * capacity_wh)


def capacity_fade_wh(throughput, capacity_wh):
    """Estimated capacity fade from cycling, in watt-hours."""
    cycles_milli = equivalent_full_cycles_milli(throughput, capacity_wh)
    fade_bp = cycles_milli * FADE_BP_PER_1000_CYCLES // 1000000
    return capacity_wh * fade_bp // 10000


def health_bp(throughput, capacity_wh):
    """Remaining capacity health in basis points."""
    if capacity_wh <= 0:
        return 0
    fade = capacity_fade_wh(throughput, capacity_wh)
    return percent_bp(capacity_wh - fade, capacity_wh)


def degradation_report(rows, config):
    """Wear summary for one planned day of battery use."""
    total = throughput_wh(rows)
    capacity = config["battery_capacity_wh"]
    return {
        "throughput_wh": total,
        "equivalent_full_cycles_milli":
            equivalent_full_cycles_milli(total, capacity),
        "capacity_fade_wh": capacity_fade_wh(total, capacity),
        "health_bp": health_bp(total, capacity),
        "charge_wh": sum(-row["battery_wh"] for row in rows
                         if row["battery_wh"] < 0),
        "discharge_wh": sum(row["battery_wh"] for row in rows
                            if row["battery_wh"] > 0),
    }
