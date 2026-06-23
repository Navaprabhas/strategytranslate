"""A tiny in-process token-bucket rate limiter for MCP tool calls.

MCP tools are computationally non-trivial (network fetches, simulations) so we
guard them with a per-tool token bucket. This keeps a single client from
overwhelming the server without requiring external infrastructure.
"""
from __future__ import annotations

import threading
import time


class RateLimitExceeded(Exception):
    pass


class TokenBucket:
    def __init__(self, rate_per_minute: float, burst: int | None = None):
        self.capacity = burst or max(1, int(rate_per_minute))
        self.tokens = float(self.capacity)
        self.refill_per_sec = rate_per_minute / 60.0
        self.updated = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, amount: float = 1.0) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self.updated
            self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_per_sec)
            self.updated = now
            if self.tokens < amount:
                raise RateLimitExceeded(
                    "Rate limit exceeded for this tool. Please retry shortly."
                )
            self.tokens -= amount


class RateLimiter:
    def __init__(self, rate_per_minute: float = 60.0):
        self._buckets: dict[str, TokenBucket] = {}
        self._rate = rate_per_minute
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = TokenBucket(self._rate)
                self._buckets[key] = bucket
        bucket.acquire()
