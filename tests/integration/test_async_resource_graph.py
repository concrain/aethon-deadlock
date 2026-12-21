"""Integration tests for AsyncResourceGraph against TcpFakeServer."""

import threading

import pytest
import pytest_asyncio
import redis.asyncio as aioredis
from fakeredis import TcpFakeServer

from aethon_deadlock.lease import AsyncLeaseManager
from aethon_deadlock.resource_graph import AsyncResourceGraph
from aethon_deadlock.results import CycleFound, NoCycle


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
class TestAsyncAddWait:
    async def test_no_cycle(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        graph = AsyncResourceGraph(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = await graph.add_wait("actor-2", "actor-1", "r1")
        assert isinstance(result, NoCycle)

    async def test_stale_hold(self, async_redis):
        graph = AsyncResourceGraph(async_redis, scope="test")
        result = await graph.add_wait("actor-2", "actor-1", "r1")
        assert isinstance(result, NoCycle)

    async def test_cycle_detected(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        graph = AsyncResourceGraph(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        await mgr.acquire("r2", "actor-2", ttl_seconds=30)
        await graph.add_wait("actor-2", "actor-1", "r1")
        result = await graph.add_wait("actor-1", "actor-2", "r2")
        assert isinstance(result, CycleFound)


@pytest.mark.asyncio
class TestAsyncRemoveWait:
    async def test_remove_wait(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        graph = AsyncResourceGraph(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        await graph.add_wait("actor-2", "actor-1", "r1")
        await graph.remove_wait("actor-2", "actor-1")
        val = await async_redis.hget("session:graph:{test}:edges", "actor-2->actor-1")
        assert val is None


@pytest.mark.asyncio
class TestAsyncReleaseHold:
    async def test_release_hold(self, async_redis):
        mgr = AsyncLeaseManager(async_redis, scope="test")
        graph = AsyncResourceGraph(async_redis, scope="test")
        await mgr.acquire("r1", "actor-1", ttl_seconds=30)
        await graph.add_wait("actor-2", "actor-1", "r1")
        removed = await graph.release_hold("actor-1", "r1")
        assert removed == 1
