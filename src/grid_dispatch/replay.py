"""Checkpoint replay, schema v1 starter.

The starter returns checkpoints unchanged. Schema v1 checkpoints must
still replay under schema v2 with explicit defaults for the new fields.
"""


def replay_checkpoint(checkpoint, day=None):
    return dict(checkpoint)
