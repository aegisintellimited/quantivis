"""
Unit and Concurrency Tests for RateLimiterProvider (QUAN-70).

Verifies:
1. Process-wide singleton lifecycle.
2. Sliding-window log behavior.
3. Atomic evaluate-all -> commit-all invariant across multiple keys:
   - Rejection on Org limit leaves User quota strictly unconsumed.
   - Rejection on User limit leaves Org quota strictly unchanged.
4. Hard active-key cardinality ceiling with fail-closed admission.
5. Opportunistic stale-key cleanup.
6. Deterministic integer Retry-After calculation.
"""
import time
import threading
import pytest

from app.core.rate_limiter import (
    InMemoryRateLimiterProvider,
    RateLimiterProvider,
    get_rate_limiter_provider,
)


@pytest.fixture()
def limiter():
    provider = InMemoryRateLimiterProvider(max_keys=10_000)
    yield provider
    provider.reset_for_tests()


def test_rate_limiter_singleton_lifecycle():
    """get_rate_limiter_provider() returns the exact same process-wide singleton."""
    p1 = get_rate_limiter_provider()
    p2 = get_rate_limiter_provider()
    assert p1 is p2
    assert isinstance(p1, RateLimiterProvider)


def test_sliding_window_single_dimension(limiter):
    """Sliding-window allows up to limit and rejects subsequent requests."""
    key = "user:101"
    limit = 3
    window = 60

    # 3 allowed
    for _ in range(limit):
        res = limiter.check_rate_limits(keys=[key], limits=[limit], window=window)
        assert res.allowed is True

    # 4th rejected
    res = limiter.check_rate_limits(keys=[key], limits=[limit], window=window)
    assert res.allowed is False
    assert res.limiting_key == key
    assert res.retry_after is not None
    assert 1 <= res.retry_after <= window


def test_atomic_rate_limiting_org_rejection(limiter):
    """If Org limit rejects, User quota MUST NOT be consumed."""
    user1_key = "user:alice"
    user2_key = "user:bob"
    org_key = "org:acme"

    user_limit = 5
    org_limit = 2
    window = 60

    # Alice uses 2 requests -> Org limit reached (2/2)
    res1 = limiter.check_rate_limits(
        keys=[user1_key, org_key], limits=[user_limit, org_limit], window=window
    )
    assert res1.allowed is True

    res2 = limiter.check_rate_limits(
        keys=[user1_key, org_key], limits=[user_limit, org_limit], window=window
    )
    assert res2.allowed is True

    # Bob (0/5 used) attempts request in Acme (2/2 used) -> Org limit rejects
    res3 = limiter.check_rate_limits(
        keys=[user2_key, org_key], limits=[user_limit, org_limit], window=window
    )
    assert res3.allowed is False
    assert res3.limiting_key == org_key

    # CRITICAL ATOMICITY INVARIANT: Bob's bucket must NOT exist or have 0 entries
    bob_bucket = limiter._buckets.get(user2_key)
    assert bob_bucket is None or len(bob_bucket) == 0


def test_atomic_rate_limiting_user_rejection(limiter):
    """If User limit rejects, Org quota MUST NOT be consumed."""
    user1_key = "user:alice"
    org_key = "org:acme"

    user_limit = 2
    org_limit = 10
    window = 60

    # Alice makes 2 requests (2/2 used)
    limiter.check_rate_limits(keys=[user1_key, org_key], limits=[user_limit, org_limit], window=window)
    limiter.check_rate_limits(keys=[user1_key, org_key], limits=[user_limit, org_limit], window=window)

    org_count_before = len(limiter._buckets[org_key])
    assert org_count_before == 2

    # Alice attempts 3rd request -> User limit rejects
    res3 = limiter.check_rate_limits(
        keys=[user1_key, org_key], limits=[user_limit, org_limit], window=window
    )
    assert res3.allowed is False
    assert res3.limiting_key == user1_key

    # CRITICAL ATOMICITY INVARIANT: Org quota must NOT have incremented
    org_count_after = len(limiter._buckets[org_key])
    assert org_count_after == 2


def test_hard_cardinality_ceiling_fail_closed(monkeypatch):
    """Under synthetic key flood, provider enforces hard key ceiling with fail-closed admission."""
    current_time = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: current_time)

    # Provider with small ceiling for testing
    small_limiter = InMemoryRateLimiterProvider(max_keys=10)

    # Populate 10 distinct active keys
    for i in range(10):
        res = small_limiter.check_rate_limits(keys=[f"flood:key:{i}"], limits=[5], window=60)
        assert res.allowed is True

    assert len(small_limiter._buckets) == 10

    # 11th new key arrives while all 10 are still active -> fail-closed rejection
    res_overflow = small_limiter.check_rate_limits(
        keys=["flood:key:overflow"], limits=[5], window=60
    )
    assert res_overflow.allowed is False
    assert res_overflow.limiting_key == "system:capacity_ceiling"
    assert res_overflow.retry_after == 60

    # Advance time past 60s window
    current_time += 65.0

    # Stale keys can now be evicted on next operation
    res_after_expiry = small_limiter.check_rate_limits(
        keys=["new:key:after:expiry"], limits=[5], window=60
    )
    assert res_after_expiry.allowed is True


def test_opportunistic_stale_key_cleanup(monkeypatch):
    """Expired keys are opportunistically cleaned up during operations."""
    current_time = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: current_time)

    limiter = InMemoryRateLimiterProvider(max_keys=100)

    # Create 5 keys
    for i in range(5):
        limiter.check_rate_limits(keys=[f"key:{i}"], limits=[5], window=10)

    assert len(limiter._buckets) == 5

    # Advance clock past window
    current_time += 15.0

    # Perform a request with key:active
    limiter.check_rate_limits(keys=["key:active"], limits=[5], window=10)

    # Opportunistic sweep sampled and cleaned up expired keys
    assert len(limiter._buckets) < 6


def test_concurrent_atomic_eval_commit():
    """Concurrent threads attempting quota consumption respect atomic limits without over-allocation."""
    limiter = InMemoryRateLimiterProvider(max_keys=100)
    key = "concurrent:test"
    limit = 20
    window = 60

    success_count = 0
    lock = threading.Lock()

    def worker():
        nonlocal success_count
        res = limiter.check_rate_limits(keys=[key], limits=[limit], window=window)
        if res.allowed:
            with lock:
                success_count += 1

    threads = [threading.Thread(target=worker) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Exactly `limit` threads must have succeeded
    assert success_count == limit
    assert len(limiter._buckets[key]) == limit
