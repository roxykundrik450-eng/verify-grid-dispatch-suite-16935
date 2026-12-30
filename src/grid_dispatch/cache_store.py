"""Plan cache backed by a real Redis server when one is configured.

Replanning the same forecast revision is common during operations, so
finished plans are cached under a fingerprint of the day. When the
REDIS_HOST environment variable is present the cache connects with
the redis-py client and issues real TCP commands. The bounded
in-process map exists only for local unit runs with no cache server
configured in the environment.
"""

import hashlib
import json
import os
import time

from .audit import canonical_json

DEFAULT_TTL_SECONDS = 900
MAX_ENTRIES = 128


def connect_redis(env=None):
    """Open a redis-py client from REDIS_HOST style environment values."""
    import redis

    source = os.environ if env is None else env
    return redis.Redis(
        host=source.get("REDIS_HOST", "localhost"),
        port=int(source.get("REDIS_PORT", "6379")),
        db=int(source.get("REDIS_DB", "0")),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def ping_redis(env=None):
    """Ping the configured Redis server over TCP and close the client."""
    client = connect_redis(env)
    try:
        return bool(client.ping())
    finally:
        client.close()


def day_cache_key(day):
    """Stable cache key derived from the forecast day content."""
    digest = hashlib.sha256(canonical_json(day).encode("utf-8"))
    return "dispatch:plan:" + digest.hexdigest()


class PlanCache:
    """TTL cache for finished plans keyed by forecast fingerprint."""

    @classmethod
    def from_env(cls, env=None, ttl_seconds=DEFAULT_TTL_SECONDS):
        """Build a cache on a live Redis client when REDIS_HOST is set."""
        source = os.environ if env is None else env
        if source.get("REDIS_HOST"):
            return cls(client=connect_redis(source),
                       ttl_seconds=ttl_seconds)
        return cls(ttl_seconds=ttl_seconds)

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
            self.client.setex(key, self.ttl_seconds, canonical_json(plan))
            self.client.sadd("dispatch:plan:index", key)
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

    def ping(self):
        """True when a live Redis client answers, False for memory mode."""
        if self.client is None:
            return False
        return bool(self.client.ping())

    def close(self):
        """Close the Redis client connection when one is held."""
        if self.client is not None:
            try:
                self.client.close()
            finally:
                self.client = None

    def stats(self):
        """Cache occupancy for the operations console."""
        return {
            "backend": "redis" if self.client is not None else "memory",
            "entries": len(self._entries),
            "ttl_seconds": self.ttl_seconds,
            "max_entries": MAX_ENTRIES,
        }
