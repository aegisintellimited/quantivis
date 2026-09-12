"""
Quantivis Simulation Lock Provider (QUAN-70).

Provides ownership-safe, process-wide in-memory mutex locking with monotonic TTL
for simulation runs against an assessment.

Invariants:
1. Mutual Exclusion: At most one simulation can execute against a given assessment at a time.
2. Ownership Safety: A lock is acquired with a unique UUIDv4 token. A caller can only
   release the lock if they supply the exact token that was granted upon acquisition.
3. Monotonic TTL: Locks auto-expire after a configured TTL (default 60 seconds) measured
   via time.monotonic() to eliminate wall-clock drift.
4. Stale Release Prevention: If a lock expires and is subsequently acquired by a new caller,
   an older caller attempting release with their stale token fails and does NOT release the new lock.
5. Process-Wide Singleton: Instantiated once per application process and shared across all requests.
"""
from __future__ import annotations

import logging
import math
import threading
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LockAcquisitionResult:
    acquired: bool
    token: Optional[str] = None
    retry_after: Optional[int] = None


@dataclass
class _LockEntry:
    token: str
    acquired_at_monotonic: float
    ttl_seconds: float


class SimulationLockProvider(ABC):
    @abstractmethod
    def acquire_lock(self, assessment_id: uuid.UUID) -> LockAcquisitionResult:
        """Attempt to acquire an exclusive lock for assessment_id."""
        pass

    @abstractmethod
    def release_lock(self, assessment_id: uuid.UUID, token: str) -> bool:
        """Release lock for assessment_id if token matches the currently held lock."""
        pass

    @abstractmethod
    def is_locked(self, assessment_id: uuid.UUID) -> bool:
        """Check whether assessment_id currently has an active lock."""
        pass

    @abstractmethod
    def reset_for_tests(self) -> None:
        """Reset all in-memory lock state for unit/integration tests."""
        pass


class InMemorySimulationLockProvider(SimulationLockProvider):
    """Thread-safe, process-wide in-memory implementation of SimulationLockProvider."""

    def __init__(self, ttl_seconds: float = 60.0):
        self._ttl_seconds = float(ttl_seconds)
        self._locks: dict[uuid.UUID, _LockEntry] = {}
        self._lock = threading.Lock()

    def acquire_lock(self, assessment_id: uuid.UUID) -> LockAcquisitionResult:
        with self._lock:
            now = time.monotonic()

            # Purge expired lock on this assessment or any stale locks
            existing = self._locks.get(assessment_id)
            if existing is not None:
                if now - existing.acquired_at_monotonic >= existing.ttl_seconds:
                    del self._locks[assessment_id]
                else:
                    remaining = max(
                        1,
                        int(math.ceil(existing.ttl_seconds - (now - existing.acquired_at_monotonic))),
                    )
                    return LockAcquisitionResult(
                        acquired=False,
                        token=None,
                        retry_after=remaining,
                    )

            # Acquire new lock
            token = str(uuid.uuid4())
            self._locks[assessment_id] = _LockEntry(
                token=token,
                acquired_at_monotonic=now,
                ttl_seconds=self._ttl_seconds,
            )
            return LockAcquisitionResult(
                acquired=True,
                token=token,
                retry_after=None,
            )

    def release_lock(self, assessment_id: uuid.UUID, token: str) -> bool:
        with self._lock:
            now = time.monotonic()
            existing = self._locks.get(assessment_id)
            if existing is None:
                return False

            # Check for TTL expiration
            if now - existing.acquired_at_monotonic >= existing.ttl_seconds:
                del self._locks[assessment_id]
                return False

            # Check token ownership
            if existing.token != token:
                logger.warning(
                    "Stale or unauthorized lock release attempt for assessment %s (token mismatch)",
                    assessment_id,
                )
                return False

            del self._locks[assessment_id]
            return True

    def is_locked(self, assessment_id: uuid.UUID) -> bool:
        with self._lock:
            now = time.monotonic()
            existing = self._locks.get(assessment_id)
            if existing is None:
                return False
            if now - existing.acquired_at_monotonic >= existing.ttl_seconds:
                del self._locks[assessment_id]
                return False
            return True

    def reset_for_tests(self) -> None:
        with self._lock:
            self._locks.clear()


# Process-wide singleton
_simulation_lock_provider_instance: Optional[SimulationLockProvider] = None
_lock_init_mutex = threading.Lock()


def get_simulation_lock_provider() -> SimulationLockProvider:
    """Return the process-wide SimulationLockProvider singleton."""
    global _simulation_lock_provider_instance
    if _simulation_lock_provider_instance is None:
        with _lock_init_mutex:
            if _simulation_lock_provider_instance is None:
                _simulation_lock_provider_instance = InMemorySimulationLockProvider(
                    ttl_seconds=settings.simulation_lock_ttl_seconds
                )
    return _simulation_lock_provider_instance


def acquire_simulation_lock_or_409(
    lock_provider: SimulationLockProvider,
    assessment_id: uuid.UUID,
) -> Optional[str]:
    """Acquire simulation lock or raise HTTP 409 Conflict.
    Returns the lock token if acquired, or None if lock is disabled."""
    if not settings.simulation_lock_enabled:
        logger.warning(
            "[RUNTIME_PROTECTION_BYPASS] Simulation lock bypassed via SIMULATION_LOCK_ENABLED=false for assessment %s",
            assessment_id,
        )
        return None

    res = lock_provider.acquire_lock(assessment_id)
    if not res.acquired:
        from fastapi import HTTPException, status
        retry_msg = f" Please retry in {res.retry_after}s." if res.retry_after else ""
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A simulation is already in progress for assessment {assessment_id}.{retry_msg}",
        )
    return res.token

