"""Tests for Dijkstra resource ordering."""

import pytest

from aethon_deadlock.exceptions import AcquisitionOrderViolation
from aethon_deadlock.resource_order import ResourceOrder


class TestConstructor:
    def test_from_list(self):
        order = ResourceOrder(["a", "b", "c"])
        assert order.rank("a") == 0
        assert order.rank("b") == 1
        assert order.rank("c") == 2

    def test_from_dict(self):
        order = ResourceOrder({"x": 10, "y": 20})
        assert order.rank("x") == 10
        assert order.rank("y") == 20

    def test_unknown_resource_raises_key_error(self):
        order = ResourceOrder(["a"])
        with pytest.raises(KeyError):
            order.rank("z")


class TestValidateAcquisition:
    def test_ascending_order_allowed(self):
        order = ResourceOrder(["a", "b", "c"])
        order.validate_acquisition("b", frozenset({"a"}))
        order.validate_acquisition("c", frozenset({"a", "b"}))

    def test_empty_held_always_allowed(self):
        order = ResourceOrder(["a", "b"])
        order.validate_acquisition("a", frozenset())

    def test_descending_order_raises(self):
        order = ResourceOrder(["a", "b", "c"])
        with pytest.raises(AcquisitionOrderViolation) as exc_info:
            order.validate_acquisition("a", frozenset({"b"}))
        assert exc_info.value.resource == "a"
        assert "b" in exc_info.value.held

    def test_equal_rank_raises(self):
        order = ResourceOrder({"x": 5, "y": 5})
        with pytest.raises(AcquisitionOrderViolation):
            order.validate_acquisition("x", frozenset({"y"}))

    def test_violators_include_all_higher(self):
        order = ResourceOrder(["a", "b", "c", "d"])
        with pytest.raises(AcquisitionOrderViolation) as exc_info:
            order.validate_acquisition("b", frozenset({"a", "c", "d"}))
        assert exc_info.value.held == frozenset({"c", "d"})


class TestSort:
    def test_sorts_by_rank(self):
        order = ResourceOrder(["z", "m", "a"])
        assert order.sort(["a", "z", "m"]) == ["z", "m", "a"]

    def test_empty_list(self):
        order = ResourceOrder(["a"])
        assert order.sort([]) == []

    def test_single_element(self):
        order = ResourceOrder(["x"])
        assert order.sort(["x"]) == ["x"]
