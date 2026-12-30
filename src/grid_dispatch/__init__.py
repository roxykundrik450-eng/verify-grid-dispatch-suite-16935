"""Microgrid day-ahead dispatch service.

The package plans 96 quarter-hour intervals for one site: forecast
ingestion, battery and feeder aware planning, independent plan
checking, milli-unit settlement and checkpoint replay, with audit,
metrics, cache and Postgres persistence alongside the core pipeline.
"""

from .checker import validate_plan
from .fixtures import generate_day, generate_scenario
from .ingest import normalize_day
from .planner import plan_day, replan
from .replay import replay_checkpoint
from .service import dispatch_day, health_probe
from .settlement import settle

__version__ = "3.0.0"

__all__ = [
    "__version__",
    "generate_day",
    "generate_scenario",
    "normalize_day",
    "plan_day",
    "replan",
    "replay_checkpoint",
    "settle",
    "validate_plan",
    "dispatch_day",
    "health_probe",
]
