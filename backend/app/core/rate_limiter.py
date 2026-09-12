"""
Quantivis Rate Limiter Provider (QUAN-70).

Provides atomic, multi-dimensional sliding-window rate limiting with monotonic timestamps,
process-wide singleton lifecycle, bounded memory via opportunistic cleanup, and hard
cardinality ceiling with fail-closed admission.

Invariants:
1. Atomic Multi-Key Quota:
   A request either consumes quota in all applicable dimensions or consumes quota in none.
   Evaluation is two-phase: evaluate all buckets without mutation; commit to all only if
   every bucket allows the requested cost.
2. Sliding-Window Log:
   Tracks monotonic timestamps per key over a configured sliding window (default 60s).
3. Bounded Memory & Stale-Key Cleanup:
   - Buckets prune expired timestamps (< now - window).
   - Opportunistic sampling sweeps K=8 keys per call to delete empty/stale buckets.
   - Hard cardinality ceiling of 10,000 active keys with fail-closed admission protects against
     memory exhaustion under synthetic-key flooding.
4. Process-Wide Singleton:
   Instantiated once per process and shared across all incoming requests.
"""
from __future__ import annotations

import collections
import logging
import math
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limiting_key: Optional[str] = None
    retry_after: Optional[int] = None
    remaining: Optional[int] = None


class RateLimiterProvider(ABC):
    @abstractmethod
    def check_rate_limits(
        self,
        keys: list[str],
        limits: list[int],
        window: int = 60,
        cost: int = 1,
    ) -> RateLimitResult:
        """Atomically evaluate and consume quota across multiple keys.

        If all keys are within limits, all consume 'cost' quota.
        If any key exceeds its limit, none consume quota.
        """
        pass

    @abstractmethod
    def reset_for_tests(self) -> None:
        """Reset all in-memory rate limiter state for unit/integration tests."""
        pass


class InMemoryRateLimiterProvider(RateLimiterProvider):
    """Thread-safe, process-wide in-memory implementation of RateLimiterProvider."""

    MAX_TRACKED_KEYS: int = 10_000
    CLEANUP_SAMPLE_SIZE: int = 8

    def __init__(self, max_keys: int = 10_000):
        self.MAX_TRACKED_KEYS = max_keys
        self._buckets: dict[str, collections.deque[float]] = {}
        self._lock = threading.Lock()

    def check_rate_limits(
        self,
        keys: list[str],
        limits: list[int],
        window: int = 60,
        cost: int = 1,
    ) -> RateLimitResult:
        if len(keys) != len(limits):
            raise ValueError(f"Length mismatch: keys ({len(keys)}) vs limits ({len(limits)})")

        with self._lock:
            now = time.monotonic()
            cutoff = now - window

            # Step 1: Hard ceiling check with fail-closed admission
            if len(self._buckets) >= self.MAX_TRACKED_KEYS:
                # Full sweep to evict all empty or expired buckets
                expired_keys = [
                    k for k, b in self._buckets.items()
                    if not b or b[-1] <= cutoff
                ]
                for k in expired_keys:
                    del self._buckets[k]

                # If still at capacity, fail-closed for any new keys to preserve memory
                if len(self._buckets) >= self.MAX_TRACKED_KEYS:
                    new_keys = [k for k in keys if k not in self._buckets]
                    if new_keys:
                        logger.warning(
                            "Rate limiter active key ceiling reached (%d keys). Fail-closed admission triggered.",
                            len(self._buckets),
                        )
                        return RateLimitResult(
                            allowed=False,
                            limiting_key="system:capacity_ceiling",
                            retry_after=window,
                            remaining=0,
                        )

            # Step 2: Opportunistic cleanup of K sampled keys
            if self._buckets:
                sample_keys = [
                    k for i, k in enumerate(self._buckets.keys())
                    if i < self.CLEANUP_SAMPLE_SIZE
                ]
                for sk in sample_keys:
                    b = self._buckets.get(sk)
                    if b is not None:
                        while b and b[0] <= cutoff:
                            b.popleft()
                        if not b and sk not in keys:
                            del self._buckets[sk]

            # Step 3: Phase 1 - Evaluate all dimensions without mutating
            max_retry_after = 0
            limiting_key = None

            for key, limit in zip(keys, limits):
                bucket = self._buckets.get(key)
                if bucket is not None:
                    while bucket and bucket[0] <= cutoff:
                        bucket.popleft()
                    current_count = len(bucket)
                else:
                    current_count = 0

                if current_count + cost > limit:
                    if bucket and len(bucket) > 0:
                        oldest_ts = bucket[0]
                        wait_time = max(1, int(math.ceil(window - (now - oldest_ts))))
                    else:
                        wait_time = window

                    if wait_time > max_retry_after:
                        max_retry_after = wait_time
                        limiting_key = key

            # If any dimension failed, commit NOTHING and return limiting details
            if limiting_key is not None:
                return RateLimitResult(
                    allowed=False,
                    limiting_key=limiting_key,
                    retry_after=max_retry_after,
                    remaining=0,
                )

            # Step 4: Phase 2 - Atomic Commit (all dimensions passed)
            min_remaining = float("inf")
            for key, limit in zip(keys, limits):
                if key not in self._buckets:
                    self._buckets[key] = collections.deque()
                bucket = self._buckets[key]
                for _ in range(cost):
                    bucket.append(now)
                rem = max(0, limit - len(bucket))
                if rem < min_remaining:
                    min_remaining = rem

            return RateLimitResult(
                allowed=True,
                limiting_key=None,
                retry_after=None,
                remaining=int(min_remaining),
            )

    def reset_for_tests(self) -> None:
        with self._lock:
            self._buckets.clear()


# Process-wide singleton
_rate_limiter_provider_instance: Optional[RateLimiterProvider] = None
_limiter_init_mutex = threading.Lock()


def get_rate_limiter_provider() -> RateLimiterProvider:
    """Return the process-wide RateLimiterProvider singleton."""
    global _rate_limiter_provider_instance
    if _rate_limiter_provider_instance is None:
        with _limiter_init_mutex:
            if _rate_limiter_provider_instance is None:
                _rate_limiter_provider_instance = InMemoryRateLimiterProvider()
    return _rate_limiter_provider_instance


def enforce_rate_limit(
    limiter: RateLimiterProvider,
    keys: list[str],
    limits: list[int],
    window: int,
    endpoint_label: str,
) -> None:
    """Enforce atomic multi-dimensional rate limits or raise HTTP 429."""
    from app.config import settings
    if not settings.rate_limiting_enabled:
        logger.warning(
            "[RUNTIME_PROTECTION_BYPASS] Rate limiting bypassed via RATE_LIMITING_ENABLED=false for %s",
            endpoint_label,
        )
        return

    result = limiter.check_rate_limits(keys=keys, limits=limits, window=window)
    if not result.allowed:
        from fastapi import HTTPException, status
        retry_after = str(result.retry_after or window)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please retry later.",
            headers={"Retry-After": retry_after},
        )

