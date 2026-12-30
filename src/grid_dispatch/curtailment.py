"""Explicit curtailment ledger for intervals that cannot be served.

When feeder, demand-response, ramp, carbon or battery limits leave
net load uncovered, the shortfall is recorded with the binding limit
named. Operations reads the ledger to explain a plan to customers,
and settlement reconciles curtailed energy from the same records.
"""

REASONS = (
    "feeder_cap",
    "demand_response_cap",
    "carbon_cap",
    "ramp_limit",
    "battery_limit",
)


def binding_reason(grid_wh, cap_wh, dr_cap_wh, carbon_ceiling_wh,
                   feeder_cap_wh, previous_grid_wh, ramp_wh):
    """Name the limit that bound grid import in one interval."""
    if dr_cap_wh is not None and grid_wh >= cap_wh:
        return "demand_response_cap"
    if carbon_ceiling_wh is not None and grid_wh >= carbon_ceiling_wh:
        return "carbon_cap"
    if grid_wh >= feeder_cap_wh:
        return "feeder_cap"
    if grid_wh >= previous_grid_wh + ramp_wh:
        return "ramp_limit"
    return "battery_limit"


class CurtailmentLedger:
    """Ordered curtailment records for one plan."""

    def __init__(self):
        self._records = []

    def add(self, index, curtailed_wh, reason):
        """Record a shortfall. Zero shortfalls are not recorded."""
        if curtailed_wh <= 0:
            return None
        if reason not in REASONS:
            raise ValueError("unknown curtailment reason %r" % (reason,))
        record = {
            "index": index,
            "curtailed_wh": curtailed_wh,
            "reason": reason,
        }
        self._records.append(record)
        return record

    def records(self):
        """Copies of every record in interval order."""
        return [dict(record) for record in self._records]

    def total_wh(self):
        """Total curtailed energy across the plan."""
        return sum(record["curtailed_wh"] for record in self._records)

    def by_reason(self):
        """Curtailed energy grouped by binding limit."""
        grouped = {}
        for record in self._records:
            grouped[record["reason"]] = (
                grouped.get(record["reason"], 0) + record["curtailed_wh"])
        return grouped

    def merge(self, other):
        """Absorb another ledger, keeping interval order."""
        self._records.extend(other.records())
        self._records.sort(key=lambda record: record["index"])
        return self

    def problems_against_rows(self, rows):
        """Mismatches between ledger records and plan row shortfalls."""
        expected = [(row["index"], row["curtailed_wh"]) for row in rows
                    if row["curtailed_wh"] > 0]
        actual = [(record["index"], record["curtailed_wh"])
                  for record in self._records]
        if actual == expected:
            return []
        return ["curtailment_records_mismatch"]


def ledger_from_records(records):
    """Rebuild a ledger from published curtailment records."""
    ledger = CurtailmentLedger()
    for record in records or []:
        ledger.add(record["index"], record["curtailed_wh"],
                   record["reason"])
    return ledger
