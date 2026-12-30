"""Checkpoint replay for long-running dispatch processes.

A checkpoint captures state of charge, grid import, interval index
and settled money so a dispatch process can restart mid-horizon and
resume from the recorded position. Replay reads the stored fields
back into the shape the planner consumes.
"""

_REQUIRED_FIELDS = ("soc_wh", "grid_wh", "interval_index", "settled_milli")


def replay_checkpoint(checkpoint, day=None):
    """Read a stored checkpoint back into dispatch state."""
    if not isinstance(checkpoint, dict):
        raise ValueError("checkpoint must be a mapping")
    state = {"schema_version": checkpoint.get("schema_version", 1)}
    for field in _REQUIRED_FIELDS:
        value = checkpoint.get(field)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("checkpoint %s must be an integer" % field)
        state[field] = value
    state["carbon_g"] = checkpoint.get("carbon_g", 0)
    state["dr_cap_wh"] = checkpoint.get("dr_cap_wh")
    state["reserve_wh"] = checkpoint.get("reserve_wh", 0)
    return state
