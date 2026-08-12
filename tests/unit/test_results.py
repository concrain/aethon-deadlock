"""Tests for frozen result dataclasses."""

from dataclasses import FrozenInstanceError

import pytest

from aethon_deadlock.results import (
    CycleCheckResult,
    CycleFound,
    DetectionResult,
    LeaseAcquired,
    LeaseDenied,
    LeaseReleased,
    LeaseRenewed,
    LeaseResult,
    NoCycle,
)


class TestLeaseAcquired:
    def test_fields(self):
        r = LeaseAcquired(resource_id="r1", owner="actor-1", ttl_seconds=30, acquired_at="2026-01-01T00:00:00Z")
        assert r.resource_id == "r1"
        assert r.owner == "actor-1"
        assert r.ttl_seconds == 30
        assert r.acquired_at == "2026-01-01T00:00:00Z"

    def test_frozen(self):
        r = LeaseAcquired(resource_id="r1", owner="a", ttl_seconds=10, acquired_at="t")
        with pytest.raises(FrozenInstanceError):
            r.owner = "b"


class TestLeaseRenewed:
    def test_fields(self):
        r = LeaseRenewed(resource_id="r1", owner="a", new_ttl_seconds=60)
        assert r.new_ttl_seconds == 60

    def test_frozen(self):
        r = LeaseRenewed(resource_id="r1", owner="a", new_ttl_seconds=60)
        with pytest.raises(FrozenInstanceError):
            r.new_ttl_seconds = 90


class TestLeaseReleased:
    def test_fields(self):
        r = LeaseReleased(resource_id="r1", owner="a")
        assert r.resource_id == "r1"
        assert r.owner == "a"


class TestLeaseDenied:
    def test_fields(self):
        r = LeaseDenied(resource_id="r1", current_owner="b", ttl_remaining=15)
        assert r.current_owner == "b"
        assert r.ttl_remaining == 15


class TestNoCycle:
    def test_fields(self):
        r = NoCycle(edges_checked=5)
        assert r.edges_checked == 5


class TestCycleFound:
    def test_fields(self):
        r = CycleFound(cycle=("a", "b", "a"), resources=("r1",))
        assert r.cycle == ("a", "b", "a")
        assert r.resources == ("r1",)


class TestDetectionResult:
    def test_no_deadlock(self):
        r = DetectionResult(deadlocked=False, cycle=None, leases_checked=3, expired_leases_cleaned=0)
        assert not r.deadlocked
        assert r.cycle is None

    def test_deadlock(self):
        r = DetectionResult(deadlocked=True, cycle=("a", "b", "a"), leases_checked=2, expired_leases_cleaned=1)
        assert r.deadlocked
        assert r.cycle == ("a", "b", "a")
        assert r.expired_leases_cleaned == 1


class TestUnionTypes:
    def test_lease_result_union(self):
        acquired = LeaseAcquired(resource_id="r", owner="a", ttl_seconds=10, acquired_at="t")
        denied = LeaseDenied(resource_id="r", current_owner="b", ttl_remaining=5)
        results: list[LeaseResult] = [acquired, denied]
        assert len(results) == 2

    def test_cycle_check_result_union(self):
        no = NoCycle(edges_checked=0)
        yes = CycleFound(cycle=("a",), resources=())
        results: list[CycleCheckResult] = [no, yes]
        assert len(results) == 2
