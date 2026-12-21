"""Integration tests for DeadlockDetector (sync) against TcpFakeServer."""

import pytest

from aethon_deadlock.detector import DeadlockDetector, Strategy
from aethon_deadlock.exceptions import DeadlockDetected
from aethon_deadlock.results import LeaseAcquired, LeaseDenied


class TestAcquireAbort:
    def test_acquire_success(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        result = det.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)

    def test_acquire_denied_no_cycle(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        det.acquire("r1", "actor-1", ttl_seconds=30)
        result = det.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result, LeaseDenied)

    def test_cycle_raises_deadlock_detected(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        det.acquire("r1", "actor-1", ttl_seconds=30)
        det.acquire("r2", "actor-2", ttl_seconds=30)
        det.acquire("r1", "actor-2", ttl_seconds=30)
        with pytest.raises(DeadlockDetected):
            det.acquire("r2", "actor-1", ttl_seconds=30)


class TestAcquireTimeout:
    def test_cycle_returns_denied_in_timeout_mode(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test", strategy=Strategy.TIMEOUT)
        det.acquire("r1", "actor-1", ttl_seconds=30)
        det.acquire("r2", "actor-2", ttl_seconds=30)
        det.acquire("r1", "actor-2", ttl_seconds=30)
        result = det.acquire("r2", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseDenied)


class TestRelease:
    def test_release_and_reacquire(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        det.acquire("r1", "actor-1", ttl_seconds=30)
        det.release("r1", "actor-1")
        result = det.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)


class TestAcquiringContextManager:
    def test_acquiring_cleans_wait_edge_on_exit(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        det.acquire("r1", "actor-1", ttl_seconds=30)
        with det.acquiring("r1", "actor-2", ttl_seconds=30) as result:
            assert isinstance(result, LeaseDenied)
        edge = redis_client.hget("session:graph:{test}:edges", "actor-2->actor-1")
        assert edge is None

    def test_acquiring_success_no_edge(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        with det.acquiring("r1", "actor-1", ttl_seconds=30) as result:
            assert isinstance(result, LeaseAcquired)

    def test_acquiring_raises_on_cycle_abort(self, redis_client):
        det = DeadlockDetector(redis_client, scope="test")
        det.acquire("r1", "actor-1", ttl_seconds=30)
        det.acquire("r2", "actor-2", ttl_seconds=30)
        det.acquire("r1", "actor-2", ttl_seconds=30)
        with pytest.raises(DeadlockDetected):
            with det.acquiring("r2", "actor-1", ttl_seconds=30):
                pass
