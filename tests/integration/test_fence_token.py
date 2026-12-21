"""Integration tests for fence token generation and monotonicity."""

from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.results import LeaseAcquired


class TestFenceTokenGeneration:
    def test_acquire_returns_fence_token(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        result = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)
        assert result.fence_token >= 1

    def test_reentrant_acquire_increments_token(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        r2 = mgr.acquire("r1", "actor-1", ttl_seconds=60)
        assert isinstance(r1, LeaseAcquired)
        assert isinstance(r2, LeaseAcquired)
        assert r2.fence_token > r1.fence_token

    def test_different_owners_get_increasing_tokens(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(r1, LeaseAcquired)
        mgr.release("r1", "actor-1")
        r2 = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)
        assert r2.fence_token > r1.fence_token

    def test_fence_token_monotonic_across_many_acquires(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        tokens = []
        for i in range(10):
            owner = f"actor-{i}"
            result = mgr.acquire("r1", owner, ttl_seconds=5)
            assert isinstance(result, LeaseAcquired)
            tokens.append(result.fence_token)
            mgr.release("r1", owner)
        assert tokens == sorted(tokens)
        assert len(set(tokens)) == len(tokens)

    def test_fence_key_survives_lease_expiry(self, redis_client):
        """Fence key has no EXPIRE — token stays monotonic even if lease key expires."""
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=1)
        assert isinstance(r1, LeaseAcquired)
        old_token = r1.fence_token
        redis_client.delete("session:lease:{test}:r1")
        r2 = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)
        assert r2.fence_token > old_token

    def test_fence_token_independent_per_resource(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        ra = mgr.acquire("res-a", "actor-1", ttl_seconds=30)
        rb = mgr.acquire("res-b", "actor-1", ttl_seconds=30)
        assert isinstance(ra, LeaseAcquired)
        assert isinstance(rb, LeaseAcquired)
        assert ra.fence_token == 1
        assert rb.fence_token == 1
