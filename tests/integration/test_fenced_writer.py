"""Integration tests for FencedWriter — atomic writes guarded by fence tokens."""

import pytest

from aethon_deadlock.exceptions import StaleFenceError
from aethon_deadlock.fenced_writer import FencedWriter
from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.results import LeaseAcquired


class TestFencedWriter:
    def test_write_with_current_token_succeeds(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        result = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)

        writer = FencedWriter(redis_client)
        ok = writer.write(
            lease_key="session:lease:{test}:r1",
            target_key="data:r1",
            fence_token=result.fence_token,
            fields={"status": "active", "owner": "actor-1"},
        )
        assert ok is True
        assert redis_client.hget("data:r1", "status") == b"active"

    def test_write_with_stale_token_raises(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(r1, LeaseAcquired)
        stale_token = r1.fence_token

        mgr.release("r1", "actor-1")
        r2 = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)

        writer = FencedWriter(redis_client)
        with pytest.raises(StaleFenceError) as exc_info:
            writer.write(
                lease_key="session:lease:{test}:r1",
                target_key="data:r1",
                fence_token=stale_token,
                fields={"status": "zombie-write"},
            )
        assert exc_info.value.presented_token == stale_token
        assert exc_info.value.current_token == r2.fence_token

    def test_write_after_lease_expiry_fence_persists(self, redis_client):
        """Fence key outlives lease — stale holder can't write even after lease expires."""
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=1)
        assert isinstance(r1, LeaseAcquired)
        old_token = r1.fence_token

        redis_client.delete("session:lease:{test}:r1")
        r2 = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)

        writer = FencedWriter(redis_client)
        with pytest.raises(StaleFenceError):
            writer.write(
                lease_key="session:lease:{test}:r1",
                target_key="data:r1",
                fence_token=old_token,
                fields={"status": "zombie"},
            )

    def test_write_does_not_modify_on_stale(self, redis_client):
        """A rejected write must not partially apply fields."""
        mgr = LeaseManager(redis_client, scope="test")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(r1, LeaseAcquired)

        mgr.release("r1", "actor-1")
        r2 = mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)

        writer = FencedWriter(redis_client)
        writer.write(
            lease_key="session:lease:{test}:r1",
            target_key="data:r1",
            fence_token=r2.fence_token,
            fields={"status": "valid"},
        )
        with pytest.raises(StaleFenceError):
            writer.write(
                lease_key="session:lease:{test}:r1",
                target_key="data:r1",
                fence_token=r1.fence_token,
                fields={"status": "overwritten"},
            )
        assert redis_client.hget("data:r1", "status") == b"valid"

    def test_fence_key_not_expired_by_acquire(self, redis_client):
        """GAP-09: fence key must persist (no EXPIRE) to maintain monotonicity.

        If the fence key were deleted, INCR restarts from 1 and an old holder
        with a high token would bypass the presented < current guard. This test
        verifies that acquire.lua does NOT set EXPIRE on the fence key.
        """
        mgr = LeaseManager(redis_client, scope="test")
        for i in range(5):
            mgr.acquire("r1", f"bump-{i}", ttl_seconds=30)
            mgr.release("r1", f"bump-{i}")
        r1 = mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(r1, LeaseAcquired)
        assert r1.fence_token > 1

        fence_key = "session:lease:{test}:r1:fence"
        ttl = redis_client.ttl(fence_key)
        assert ttl == -1, f"fence key has TTL={ttl}; must be persistent (no EXPIRE)"
