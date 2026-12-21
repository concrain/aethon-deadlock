"""Integration tests for LeaseManager against TcpFakeServer."""

import pytest

from aethon_deadlock.exceptions import LeaseExpired, LeaseNotHeld
from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.results import LeaseAcquired, LeaseDenied, LeaseReleased, LeaseRenewed


class TestAcquire:
    def test_acquire_success(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        result = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)
        assert result.resource_id == "r1"
        assert result.owner == "actor-1"
        assert result.ttl_seconds == 30

    def test_acquire_denied_by_existing_holder(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result, LeaseDenied)
        assert result.current_owner == "actor-1"
        assert result.ttl_remaining > 0

    def test_acquire_same_owner_reentrant(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = mgr.acquire("r1", "actor-1", ttl_seconds=60)
        assert isinstance(result, LeaseAcquired)
        assert result.owner == "actor-1"
        assert result.ttl_seconds == 60

    def test_acquire_records_hold(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        hold = redis_client.hget("session:graph:{test}:holds", "actor-1:r1")
        assert hold is not None


class TestRelease:
    def test_release_success(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = mgr.release("r1", "actor-1")
        assert isinstance(result, LeaseReleased)
        assert result.owner == "actor-1"

    def test_release_clears_lease_key(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        mgr.release("r1", "actor-1")
        assert redis_client.get("session:lease:{test}:r1") is None

    def test_release_by_non_holder_raises(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        with pytest.raises(LeaseNotHeld):
            mgr.release("r1", "actor-2")

    def test_release_nonexistent_raises(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        with pytest.raises(LeaseNotHeld):
            mgr.release("r1", "actor-1")


class TestRenew:
    def test_renew_success(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=10)
        result = mgr.renew("r1", "actor-1", ttl_seconds=60)
        assert isinstance(result, LeaseRenewed)
        assert result.new_ttl_seconds == 60

    def test_renew_by_non_holder_raises(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        with pytest.raises(LeaseNotHeld):
            mgr.renew("r1", "actor-2", ttl_seconds=60)

    def test_renew_expired_raises(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        with pytest.raises(LeaseExpired):
            mgr.renew("r1", "actor-1", ttl_seconds=60)


class TestScopeIsolation:
    def test_different_scopes_independent(self, redis_client):
        mgr_a = LeaseManager(redis_client, scope="scope-a")
        mgr_b = LeaseManager(redis_client, scope="scope-b")
        result_a = mgr_a.acquire("r1", "actor-1", ttl_seconds=30)
        result_b = mgr_b.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result_a, LeaseAcquired)
        assert isinstance(result_b, LeaseAcquired)
