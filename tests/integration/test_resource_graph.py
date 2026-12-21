"""Integration tests for ResourceGraph against TcpFakeServer."""

from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.resource_graph import ResourceGraph
from aethon_deadlock.results import CycleFound, NoCycle


class TestAddWait:
    def test_no_cycle_two_actors(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        graph = ResourceGraph(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        result = graph.add_wait("actor-2", "actor-1", "r1")
        assert isinstance(result, NoCycle)

    def test_stale_hold_returns_no_cycle(self, redis_client):
        graph = ResourceGraph(redis_client, scope="test")
        result = graph.add_wait("actor-2", "actor-1", "r1")
        assert isinstance(result, NoCycle)

    def test_cycle_detected_two_actors(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        graph = ResourceGraph(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        mgr.acquire("r2", "actor-2", ttl_seconds=30)
        graph.add_wait("actor-2", "actor-1", "r1")
        result = graph.add_wait("actor-1", "actor-2", "r2")
        assert isinstance(result, CycleFound)

    def test_cycle_detected_three_actors(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        graph = ResourceGraph(redis_client, scope="test")
        mgr.acquire("r1", "a", ttl_seconds=30)
        mgr.acquire("r2", "b", ttl_seconds=30)
        mgr.acquire("r3", "c", ttl_seconds=30)
        graph.add_wait("b", "a", "r1")
        graph.add_wait("c", "b", "r2")
        result = graph.add_wait("a", "c", "r3")
        assert isinstance(result, CycleFound)


class TestRemoveWait:
    def test_remove_wait_edge(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        graph = ResourceGraph(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        graph.add_wait("actor-2", "actor-1", "r1")
        graph.remove_wait("actor-2", "actor-1")
        assert redis_client.hget("session:graph:{test}:edges", "actor-2->actor-1") is None


class TestReleaseHold:
    def test_release_hold_cleans_edges(self, redis_client):
        mgr = LeaseManager(redis_client, scope="test")
        graph = ResourceGraph(redis_client, scope="test")
        mgr.acquire("r1", "actor-1", ttl_seconds=30)
        graph.add_wait("actor-2", "actor-1", "r1")
        removed = graph.release_hold("actor-1", "r1")
        assert removed == 1
        assert redis_client.hget("session:graph:{test}:holds", "actor-1:r1") is None


class TestScopeIsolation:
    def test_different_scopes_independent(self, redis_client):
        mgr_a = LeaseManager(redis_client, scope="scope-a")
        mgr_b = LeaseManager(redis_client, scope="scope-b")
        graph_a = ResourceGraph(redis_client, scope="scope-a")
        graph_b = ResourceGraph(redis_client, scope="scope-b")
        mgr_a.acquire("r1", "actor-1", ttl_seconds=30)
        mgr_b.acquire("r1", "actor-1", ttl_seconds=30)
        mgr_a.acquire("r2", "actor-2", ttl_seconds=30)
        graph_a.add_wait("actor-2", "actor-1", "r1")
        result = graph_b.add_wait("actor-2", "actor-1", "r1")
        assert isinstance(result, NoCycle)
