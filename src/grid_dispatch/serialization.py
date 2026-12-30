"""Canonical serialization and integrity envelopes for dispatch data.

Plans, checkpoints and settlements cross process boundaries as JSON.
The envelope format pairs a payload with its SHA-256 checksum so a
truncated or edited file is refused at load time instead of being
planned or settled as if it were intact.
"""

import hashlib
import json

from .audit import canonical_json

ENVELOPE_VERSION = 1


def checksum(payload):
    """SHA-256 of the canonical encoding of a payload."""
    material = canonical_json(payload).encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def day_fingerprint(day):
    """Short fingerprint identifying one forecast revision."""
    return checksum(day)[:16]


def plan_fingerprint(plan):
    """Short fingerprint identifying one finished plan."""
    return checksum(plan)[:16]


def envelope(payload, kind):
    """Wrap a payload with its kind and integrity checksum."""
    return {
        "envelope_version": ENVELOPE_VERSION,
        "kind": kind,
        "checksum": checksum(payload),
        "payload": payload,
    }


def open_envelope(wrapped, expected_kind=None):
    """Verify an envelope and return its payload."""
    if not isinstance(wrapped, dict):
        raise ValueError("envelope must be a mapping")
    if wrapped.get("envelope_version") != ENVELOPE_VERSION:
        raise ValueError("unsupported envelope version")
    if expected_kind is not None and wrapped.get("kind") != expected_kind:
        raise ValueError("envelope kind %r is not %r"
                         % (wrapped.get("kind"), expected_kind))
    payload = wrapped.get("payload")
    if wrapped.get("checksum") != checksum(payload):
        raise ValueError("envelope checksum mismatch")
    return payload


def dumps_pretty(payload):
    """Human readable JSON for console output and saved files."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def loads_checked(text, expected_kind=None):
    """Parse JSON text, verifying the envelope when one is present."""
    payload = json.loads(text)
    if isinstance(payload, dict) and "envelope_version" in payload:
        return open_envelope(payload, expected_kind)
    return payload
