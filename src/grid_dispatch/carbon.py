"""Carbon budget pacing across the dispatch horizon.

The day carries one carbon cap in grams. Spending the whole budget in
the morning would force grid import off a cliff in the evening and
break the ramp limit on the way down, so the planner paces spend
against the intervals that remain and turns a tight cap into a smooth
ramp-down with explicit curtailment.
"""

from .units import interval_carbon_g, percent_bp

PACE_NUMERATOR = 2
PACE_DENOMINATOR = 1


def pacing_budget_g(carbon_left_g, intervals_remaining):
    """Grams that may be spent in the current interval under pacing."""
    if intervals_remaining <= 1:
        return max(0, carbon_left_g)
    fair_share = carbon_left_g // intervals_remaining
    paced = fair_share * PACE_NUMERATOR // PACE_DENOMINATOR
    return max(0, min(carbon_left_g, paced))


def ceiling_for_budget_wh(budget_g, carbon_g_per_kwh):
    """Grid import whose carbon cost fits a gram budget."""
    if carbon_g_per_kwh <= 0:
        return None
    return budget_g * 1000 // carbon_g_per_kwh


class CarbonBudget:
    """Running carbon account for one dispatch day."""

    def __init__(self, cap_g):
        self.cap_g = cap_g
        self.used_g = 0

    @property
    def left_g(self):
        """Grams remaining before the cap binds."""
        return self.cap_g - self.used_g

    def spend(self, grid_wh, carbon_g_per_kwh):
        """Record one interval of import and return its carbon cost."""
        cost = interval_carbon_g(grid_wh, carbon_g_per_kwh)
        self.used_g += cost
        return cost

    def ceiling_wh(self, intervals_remaining, carbon_g_per_kwh):
        """Paced import ceiling for the current interval."""
        budget = pacing_budget_g(self.left_g, intervals_remaining)
        return ceiling_for_budget_wh(budget, carbon_g_per_kwh)

    def summary(self):
        """Budget consumption for reports and audit records."""
        return {
            "cap_g": self.cap_g,
            "used_g": self.used_g,
            "left_g": self.left_g,
            "used_bp": percent_bp(self.used_g, self.cap_g),
            "within_cap": self.used_g <= self.cap_g,
        }


def projected_carbon_g(day, grid_series):
    """Carbon total if import followed a candidate series."""
    total = 0
    for row, grid_wh in zip(day["intervals"], grid_series):
        total += interval_carbon_g(grid_wh, row["carbon_g_per_kwh"])
    return total
