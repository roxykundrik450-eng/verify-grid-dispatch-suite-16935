"""Forecast ingestion for the feeder dispatch service.

Forecast files arrive as JSON mappings with a site config and a list
of quarter-hour intervals. Ingestion sorts the intervals, fills the
site fields the planner reads, and hands a normalized day to the rest
of the pipeline. The service has accepted this shape since the first
feeder-only release.
"""

_CONFIG_FALLBACKS = {
    "battery_capacity_wh": 0,
    "min_soc_wh": 0,
    "initial_soc_wh": 0,
    "max_charge_wh": 0,
    "max_discharge_wh": 0,
    "feeder_cap_wh": 0,
}

_INTERVAL_FIELDS = (
    "load_wh",
    "solar_wh",
    "price_milli_per_kwh",
    "carbon_g_per_kwh",
)


def _coerce_int(value):
    """Best effort integer coercion for forecast file values."""
    if value is None:
        return 0
    return int(value)


def _normalize_config(raw_config):
    config = dict(raw_config or {})
    for field, fallback in _CONFIG_FALLBACKS.items():
        config.setdefault(field, fallback)
    return config


def _normalize_interval(row):
    interval = {"index": _coerce_int(row.get("index", 0))}
    for field in _INTERVAL_FIELDS:
        interval[field] = _coerce_int(row.get(field, 0))
    interval["dr_cap_wh"] = row.get("dr_cap_wh")
    return interval


def normalize_day(raw, require_full_day=True):
    """Normalize a forecast day mapping for the dispatch pipeline."""
    if not isinstance(raw, dict):
        raise ValueError("day must be a mapping")
    raw_intervals = raw.get("intervals") or []
    intervals = [_normalize_interval(row) for row in raw_intervals]
    intervals.sort(key=lambda row: row["index"])
    if require_full_day and len(intervals) != 96:
        raise ValueError("full day must have 96 intervals")
    return {
        "schema_version": raw.get("schema_version", 1),
        "seed": raw.get("seed"),
        "config": _normalize_config(raw.get("config")),
        "intervals": intervals,
    }


def dr_cap_for(day, row):
    """Demand-response cap recorded on one forecast row, if any."""
    return row.get("dr_cap_wh")
