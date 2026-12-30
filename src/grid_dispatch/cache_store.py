"""Plan cache with a Redis wire encoding and an in-process fallback.

Replanning the same forecast revision is common during operations, so
finished plans are cached under a fingerprint of the day. The cache
speaks to a Redis client when one is supplied and otherwise keeps a
bounded in-process map, which keeps offline runs dependency free.
"""

import hashlib
import json
import time

from .audit import canonical_json

DEFAULT_TTL_SECONDS = 900
MAX_ENTRIES = 128


def encode_command(*args):
    """Encode one command in Redis RESP array form."""
    parts = [("*%d\r\n" % len(args)).encode("ascii")]
    for arg in args:
        data = arg if isinstance(arg, bytes) else str(arg).encode("utf-8")
        parts.append(("$%d\r\n" % len(data)).encode("ascii"))
        parts.append(data + b"\r\n")
    return b"".join(parts)


def day_cache_key(day):
    """Stable cache key derived from the forecast day content."""
    digest = hashlib.sha256(canonical_json(day).encode("utf-8"))
    return "dispatch:plan:" + digest.hexdigest()


class PlanCache:
    """TTL cache for finished plans keyed by forecast fingerprint."""

    def __init__(self, client=None, ttl_seconds=DEFAULT_TTL_SECONDS,
                 clock=None):
        self.client = client
        self.ttl_seconds = ttl_seconds
        self.clock = clock or time.monotonic
        self._entries = {}

    def get(self, day):
        """Cached plan for a day, or None on a miss or expiry."""
        key = day_cache_key(day)
        if self.client is not None:
            raw = self.client.get(key)
            return json.loads(raw) if raw else None
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, plan = entry
        if self.clock() >= expires_at:
            del self._entries[key]
            return None
        return json.loads(json.dumps(plan))

    def put(self, day, plan):
        """Store a plan under the fingerprint of its forecast day."""
        key = day_cache_key(day)
        if self.client is not None:
            self.client.set(key, canonical_json(plan),
                            ex=self.ttl_seconds)
            return key
        if len(self._entries) >= MAX_ENTRIES and key not in self._entries:
            oldest = min(self._entries,
                         key=lambda name: self._entries[name][0])
            del self._entries[oldest]
        self._entries[key] = (self.clock() + self.ttl_seconds,
                              json.loads(json.dumps(plan)))
        return key

    def invalidate(self, day):
        """Drop any cached plan for one forecast day."""
        key = day_cache_key(day)
        if self.client is not None:
            self.client.delete(key)
        self._entries.pop(key, None)

    def stats(self):
        """Cache occupancy for the operations console."""
        return {
            "backend": "redis" if self.client is not None else "memory",
            "entries": len(self._entries),
            "ttl_seconds": self.ttl_seconds,
            "max_entries": MAX_ENTRIES,
        }
