"""
Unit and Concurrency Tests for SimulationLockProvider (QUAN-70).

Verifies:
1. Process-wide singleton lifecycle.
2. Ownership-safe lock tokens.
3. Mutual exclusion and contention.
4. Monotonic TTL auto-expiration.
5. Stale owner cannot release newer lock.
6. Independent locks across distinct assessments.
"""
import time
import uuid
import pytest

from app.core.simulation_lock import (
    InMemorySimulationLockProvider,
    SimulationLockProvider,
    get_simulation_lock_provider,
)


@pytest.fixture()
def lock_provider():
    provider = InMemorySimulationLockProvider(ttl_seconds=60.0)
    yield provider
    provider.reset_for_tests()


def test_simulation_lock_singleton_lifecycle():
    """get_simulation_lock_provider() returns the exact same process-wide singleton instance."""
    p1 = get_simulation_lock_provider()
    p2 = get_simulation_lock_provider()
    assert p1 is p2
    assert isinstance(p1, SimulationLockProvider)


def test_simulation_lock_basic_acquire_release(lock_provider):
    """Acquiring a lock returns a token; releasing with that token succeeds."""
    aid = uuid.uuid4()
    res = lock_provider.acquire_lock(aid)
    assert res.acquired is True
    assert res.token is not None
    assert lock_provider.is_locked(aid) is True

    # Successful release
    released = lock_provider.release_lock(aid, res.token)
    assert released is True
    assert lock_provider.is_locked(aid) is False

    # Second release fails (already released)
    assert lock_provider.release_lock(aid, res.token) is False


def test_simulation_lock_mutual_exclusion(lock_provider):
    """While locked, a second acquire for the same assessment is rejected."""
    aid = uuid.uuid4()
    res1 = lock_provider.acquire_lock(aid)
    assert res1.acquired is True

    # Second caller rejected
    res2 = lock_provider.acquire_lock(aid)
    assert res2.acquired is False
    assert res2.token is None
    assert res2.retry_after is not None
    assert 1 <= res2.retry_after <= 60

    # Once released, second caller can acquire
    lock_provider.release_lock(aid, res1.token)
    res3 = lock_provider.acquire_lock(aid)
    assert res3.acquired is True


def test_simulation_lock_token_mismatch_rejected(lock_provider):
    """Releasing with an incorrect token fails and leaves the lock active."""
    aid = uuid.uuid4()
    res = lock_provider.acquire_lock(aid)
    assert res.acquired is True

    # Wrong token release
    assert lock_provider.release_lock(aid, "wrong-token-12345") is False
    assert lock_provider.is_locked(aid) is True

    # Correct token release
    assert lock_provider.release_lock(aid, res.token) is True
    assert lock_provider.is_locked(aid) is False


def test_simulation_lock_monotonic_ttl_expiration(monkeypatch):
    """Lock auto-expires after configured TTL using monotonic clock."""
    current_time = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: current_time)

    provider = InMemorySimulationLockProvider(ttl_seconds=10.0)
    aid = uuid.uuid4()

    res = provider.acquire_lock(aid)
    assert res.acquired is True
    assert provider.is_locked(aid) is True

    # Advance monotonic time by 5s (still locked)
    current_time += 5.0
    assert provider.is_locked(aid) is True
    res_retry = provider.acquire_lock(aid)
    assert res_retry.acquired is False
    assert res_retry.retry_after == 5

    # Advance monotonic time past TTL (now expired)
    current_time += 6.0  # total +11s
    assert provider.is_locked(aid) is False

    # New caller can now acquire
    res_new = provider.acquire_lock(aid)
    assert res_new.acquired is True
    assert res_new.token != res.token


def test_simulation_lock_stale_owner_cannot_release_new_lock(monkeypatch):
    """If lock auto-expires and is re-acquired, the previous owner cannot release the new lock."""
    current_time = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: current_time)

    provider = InMemorySimulationLockProvider(ttl_seconds=10.0)
    aid = uuid.uuid4()

    # Caller 1 acquires Lock 1
    res1 = provider.acquire_lock(aid)
    assert res1.acquired is True

    # Lock 1 expires
    current_time += 15.0

    # Caller 2 acquires Lock 2
    res2 = provider.acquire_lock(aid)
    assert res2.acquired is True
    assert res2.token != res1.token

    # Caller 1 tries to release with stale Token 1
    released = provider.release_lock(aid, res1.token)
    assert released is False

    # Lock 2 is STILL held by Caller 2
    assert provider.is_locked(aid) is True

    # Caller 2 successfully releases with Token 2
    assert provider.release_lock(aid, res2.token) is True
    assert provider.is_locked(aid) is False


def test_simulation_lock_independent_assessments(lock_provider):
    """Locks on distinct assessments operate completely independently."""
    aid1 = uuid.uuid4()
    aid2 = uuid.uuid4()

    res1 = lock_provider.acquire_lock(aid1)
    res2 = lock_provider.acquire_lock(aid2)

    assert res1.acquired is True
    assert res2.acquired is True
    assert res1.token != res2.token

    assert lock_provider.is_locked(aid1) is True
    assert lock_provider.is_locked(aid2) is True

    lock_provider.release_lock(aid1, res1.token)
    assert lock_provider.is_locked(aid1) is False
    assert lock_provider.is_locked(aid2) is True

    lock_provider.release_lock(aid2, res2.token)
    assert lock_provider.is_locked(aid2) is False
