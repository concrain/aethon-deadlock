"""Tests for the exception hierarchy."""

import pytest

from aethon_deadlock.exceptions import (
    AcquisitionOrderViolation,
    DeadlockDetected,
    DeadlockError,
    LeaseError,
    LeaseExpired,
    LeaseNotHeld,
)


class TestDeadlockDetected:
    def test_inherits_deadlock_error_and_runtime_error(self):
        exc = DeadlockDetected(cycle=("a", "b", "a"), resources=("r1", "r2"))
        assert isinstance(exc, DeadlockError)
        assert isinstance(exc, RuntimeError)

    def test_stores_cycle_and_resources(self):
        exc = DeadlockDetected(cycle=("a", "b", "a"), resources=("r1", "r2"))
        assert exc.cycle == ("a", "b", "a")
        assert exc.resources == ("r1", "r2")

    def test_message_contains_cycle_path(self):
        exc = DeadlockDetected(cycle=("a", "b", "c", "a"), resources=("r1",))
        assert "a -> b -> c -> a" in str(exc)

    def test_raisable_and_catchable_as_runtime_error(self):
        with pytest.raises(RuntimeError):
            raise DeadlockDetected(cycle=("x",), resources=())


class TestLeaseErrors:
    def test_lease_error_hierarchy(self):
        assert issubclass(LeaseError, DeadlockError)
        assert issubclass(LeaseExpired, LeaseError)
        assert issubclass(LeaseNotHeld, LeaseError)

    def test_lease_expired_raisable(self):
        with pytest.raises(LeaseError):
            raise LeaseExpired("expired")

    def test_lease_not_held_raisable(self):
        with pytest.raises(LeaseError):
            raise LeaseNotHeld("not held")


class TestAcquisitionOrderViolation:
    def test_stores_resource_and_held(self):
        held = frozenset({"r2", "r3"})
        exc = AcquisitionOrderViolation(resource="r1", held=held)
        assert exc.resource == "r1"
        assert exc.held == held

    def test_inherits_deadlock_error(self):
        exc = AcquisitionOrderViolation(resource="r1", held=frozenset())
        assert isinstance(exc, DeadlockError)

    def test_message_contains_resource(self):
        exc = AcquisitionOrderViolation(resource="r1", held=frozenset({"r2"}))
        assert "r1" in str(exc)
