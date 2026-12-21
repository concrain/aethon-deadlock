"""Async integration tests for fence token and fenced writer."""

import asyncio
import threading

import pytest
import pytest_asyncio
import redis.asyncio as aioredis
from fakeredis import TcpFakeServer

from aethon_deadlock.exceptions import AcquireTimeout, StaleFenceError
from aethon_deadlock.fenced_writer import AsyncFencedWriter
from aethon_deadlock.lease import AsyncLeaseManager
from aethon_deadlock.results import LeaseAcquired


@pytest.fixture(scope="module")
def async_fake_server():
    server = TcpFakeServer(("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()


@pytest_asyncio.fixture()
async def async_redis(async_fake_server):
    host, port = async_fake_server.server_address
    client = aioredis.Redis(host=host, port=port, db=0, decode_responses=False, protocol=3)
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.mark.asyncio
class TestAsyncFenceToken:
    async def test_acquire_returns_fence_token(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        result = await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)
        assert result.fence_token >= 1

    async def test_reentrant_increments(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        r1 = await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        r2 = await mgr.acquire("r1", "actor-1", ttl_seconds=60)
        assert isinstance(r1, LeaseAcquired)
        assert isinstance(r2, LeaseAcquired)
        assert r2.fence_token > r1.fence_token


@pytest.mark.asyncio
class TestAsyncFencedWriter:
    async def test_write_succeeds_with_current_token(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        result = await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)

        writer = AsyncFencedWriter(async_redis)
        ok = await writer.write(
            lease_key="session:lease:{test}:r1",
            target_key="data:r1",
            fence_token=result.fence_token,
            fields={"status": "active"},
        )
        assert ok is True

    async def test_write_rejects_stale_token(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        r1 = await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(r1, LeaseAcquired)
        await mgr.release("r1", "actor-1")

        r2 = await mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(r2, LeaseAcquired)

        writer = AsyncFencedWriter(async_redis)
        with pytest.raises(StaleFenceError):
            await writer.write(
                lease_key="session:lease:{test}:r1",
                target_key="data:r1",
                fence_token=r1.fence_token,
                fields={"status": "zombie"},
            )


@pytest.mark.asyncio
class TestAsyncBlockingAcquire:
    async def test_immediate_acquire(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        result = await mgr.acquire_blocking("r1", "actor-1", ttl_seconds=30, timeout_seconds=5.0)
        assert isinstance(result, LeaseAcquired)
        assert result.fence_token >= 1

    async def test_blocks_then_acquires(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "holder", ttl_seconds=30)

        async def release_later():
            await asyncio.sleep(0.3)
            await mgr.release("r1", "holder")

        task = asyncio.create_task(release_later())
        result = await mgr.acquire_blocking(
            "r1", "waiter", ttl_seconds=30, timeout_seconds=5.0, poll_interval=0.1,
        )
        await task
        assert isinstance(result, LeaseAcquired)
        assert result.owner == "waiter"

    async def test_timeout_raises(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "holder", ttl_seconds=300)

        with pytest.raises(AcquireTimeout) as exc_info:
            await mgr.acquire_blocking(
                "r1", "waiter", ttl_seconds=30,
                timeout_seconds=1.0, poll_interval=0.2,
            )
        assert exc_info.value.resource_id == "r1"
