"""Integration tests for AsyncDeadlockDetector against TcpFakeServer."""

import threading

import pytest
import pytest_asyncio
import redis.asyncio as aioredis
from fakeredis import TcpFakeServer

from aethon_deadlock.detector import AsyncDeadlockDetector, Strategy
from aethon_deadlock.exceptions import DeadlockDetected
from aethon_deadlock.results import LeaseAcquired, LeaseDenied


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
        det = AsyncDeadlockDetector(async_redis, scope="test")
        result = await det.acquire("r1", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)

    async def test_cycle_raises(self, async_redis):
        det = AsyncDeadlockDetector(async_redis, scope="test")
        await det.acquire("r1", "actor-1", ttl_seconds=30)
        await det.acquire("r2", "actor-2", ttl_seconds=30)
        await det.acquire("r1", "actor-2", ttl_seconds=30)
        with pytest.raises(DeadlockDetected):
            await det.acquire("r2", "actor-1", ttl_seconds=30)

    async def test_timeout_strategy_returns_denied(self, async_redis):
        det = AsyncDeadlockDetector(async_redis, scope="test", strategy=Strategy.TIMEOUT)
        await det.acquire("r1", "actor-1", ttl_seconds=30)
        await det.acquire("r2", "actor-2", ttl_seconds=30)
        await det.acquire("r1", "actor-2", ttl_seconds=30)
        result = await det.acquire("r2", "actor-1", ttl_seconds=30)
        assert isinstance(result, LeaseDenied)


@pytest.mark.asyncio
class TestAsyncRelease:
    async def test_release_and_reacquire(self, async_redis):
        det = AsyncDeadlockDetector(async_redis, scope="test")
        await det.acquire("r1", "actor-1", ttl_seconds=30)
        await det.release("r1", "actor-1")
        result = await det.acquire("r1", "actor-2", ttl_seconds=30)
        assert isinstance(result, LeaseAcquired)
