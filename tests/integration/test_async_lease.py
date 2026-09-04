"""Integration tests for AsyncLeaseManager against TcpFakeServer."""

import threading

import pytest
import pytest_asyncio
import redis.asyncio as aioredis
from fakeredis import TcpFakeServer

from aethon_deadlock.exceptions import LeaseExpired, LeaseNotHeld
from aethon_deadlock.lease import AsyncLeaseManager
from aethon_deadlock.results import LeaseAcquired, LeaseDenied, LeaseReleased, LeaseRenewed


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
class TestAsyncAcquire:
    async def test_acquire_success(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        result = await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)
        assert result.owner == "actor-1"

    async def test_acquire_denied(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = await mgr.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result, LeaseDenied)
        assert result.current_owner == "actor-1"

    async def test_acquire_same_owner_reentrant(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = await mgr.acquire("r1", "actor-1", ttl_seconds=60)
        assert isinstance(result, LeaseAcquired)
        assert result.owner == "actor-1"
        assert result.ttl_seconds == 60


@pytest.mark.asyncio
class TestAsyncRelease:
    async def test_release_success(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = await mgr.release("r1", "actor-1")
        assert isinstance(result, LeaseReleased)

    async def test_release_non_holder_raises(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        with pytest.raises(LeaseNotHeld):
            await mgr.release("r1", "actor-2")


@pytest.mark.asyncio
class TestAsyncRenew:
    async def test_renew_success(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=10)
        result = await mgr.renew("r1", "actor-1", ttl_seconds=60)
        assert isinstance(result, LeaseRenewed)

    async def test_renew_expired_raises(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        with pytest.raises(LeaseExpired):
            await mgr.renew("r1", "actor-1", ttl_seconds=60)

    async def test_renew_non_holder_raises(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        with pytest.raises(LeaseNotHeld):
            await mgr.renew("r1", "actor-2", ttl_seconds=60)
