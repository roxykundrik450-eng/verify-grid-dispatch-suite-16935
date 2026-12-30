"""Hash-chained audit trail for dispatch decisions.

Each entry links to the hash of the entry before it, so a plan,
settlement or checkpoint replay can be traced back through the exact
sequence of decisions that produced it and any later edit breaks the
chain at the edited entry.
"""

import hashlib
import json

GENESIS_HASH = "0" * 64


def canonical_json(payload):
    """Stable JSON encoding used for hashing and fingerprints."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def event_hash(previous_hash, entry):
    """Hash of one audit entry chained to its predecessor."""
    material = previous_hash + canonical_json({
        "seq": entry["seq"],
        "kind": entry["kind"],
        "actor": entry["actor"],
        "payload": entry["payload"],
    })
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class AuditTrail:
    """Append-only in-memory audit chain for one dispatch run."""

    def __init__(self, actor="dispatcher"):
        self.actor = actor
        self._entries = []

    def append(self, kind, payload):
        """Append an event and return the sealed entry."""
        previous = self._entries[-1]["hash"] if self._entries \
            else GENESIS_HASH
        entry = {
            "seq": len(self._entries),
            "kind": kind,
            "actor": self.actor,
            "payload": payload,
            "prev_hash": previous,
        }
        entry["hash"] = event_hash(previous, entry)
        self._entries.append(entry)
        return dict(entry)

    def entries(self):
        """Copies of every sealed entry in order."""
        return [dict(entry) for entry in self._entries]

    def head_hash(self):
        """Hash of the latest entry, or the genesis hash when empty."""
        if not self._entries:
            return GENESIS_HASH
        return self._entries[-1]["hash"]

    def summary(self):
        """Entry counts by kind plus the current head hash."""
        counts = {}
        for entry in self._entries:
            counts[entry["kind"]] = counts.get(entry["kind"], 0) + 1
        return {"entries": len(self._entries), "by_kind": counts,
                "head_hash": self.head_hash()}


def verify_chain(entries):
    """True when sequence, links and hashes all check out."""
    previous = GENESIS_HASH
    for position, entry in enumerate(entries):
        if entry.get("seq") != position:
            return False
        if entry.get("prev_hash") != previous:
            return False
        if entry.get("hash") != event_hash(previous, entry):
            return False
        previous = entry["hash"]
    return True
