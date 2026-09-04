"""Integration tests for acquire_blocking — poll-wait lease acquisition."""

import threading
import time

import pytest

from aethon_deadlock.exceptions import AcquireTimeout
from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.results import LeaseAcquired


class TestBlockingAcquire:
    def test_blocks_then_acquires_after_release(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "holder", ttl_seconds=30)

        def release_after_delay():
            time.sleep(0.3)
            mgr.release("r1", "holder")

        t = threading.Thread(target=release_after_delay)
        t.start()
        result = mgr.acquire_blocking("r1", "waiter", ttl_seconds=30, timeout_seconds=5.0)
        t.join()
        assert isinstance(result, LeaseAcquired)
        assert result.owner == "waiter"
        assert result.fence_token >= 1

    def test_timeout_raises_acquire_timeout(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        mgr.acquire("r1", "holder", ttl_seconds=300)

        with pytest.raises(AcquireTimeout) as exc_info:
            mgr.acquire_blocking(
                "r1", "waiter", ttl_seconds=30,
                timeout_seconds=1.0, poll_interval=0.2,
            )
        assert exc_info.value.resource_id == "r1"
        assert exc_info.value.owner == "waiter"
        assert exc_info.value.waited_seconds == 1.0

    def test_immediate_acquire_no_wait(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        result = mgr.acquire_blocking("r1", "actor-1", ttl_seconds=30, timeout_seconds=5.0)
        assert isinstance(result, LeaseAcquired)
        assert result.fence_token >= 1

    def test_n_thread_contention_all_succeed(self, redis_client):
        """4 threads contend for the same resource — all must eventually acquire."""
        mgr = LeaseManager(redis_client, scope="test")
        results = [None] * 4
        errors = [None] * 4

        def contend(idx):
            try:
                r = mgr.acquire_blocking(
                    "shared", f"thread-{idx}", ttl_seconds=1,
                    timeout_seconds=10.0, poll_interval=0.1,
                )
                results[idx] = r
                time.sleep(0.1)
                mgr.release("shared", f"thread-{idx}")
            except Exception as e:
                errors[idx] = e

        threads = [threading.Thread(target=contend, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        for i in range(4):
            assert errors[i] is None, f"thread-{i} failed: {errors[i]}"
            assert isinstance(results[i], LeaseAcquired), f"thread-{i} did not acquire"

        tokens = [r.fence_token for r in results]
        assert len(set(tokens)) == 4
