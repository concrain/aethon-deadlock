"""Tests for DAG transitive closure (ScopedGate)."""

from aethon_deadlock.scoped_gate import ScopedGate


class TestCone:
    def test_single_node_no_edges(self):
        gate = ScopedGate({"a": []})
        assert gate.cone("a") == frozenset({"a"})

    def test_linear_chain(self):
        gate = ScopedGate({"a": ["b"], "b": ["c"], "c": []})
        assert gate.cone("a") == frozenset({"a", "b", "c"})

    def test_diamond_dag(self):
        gate = ScopedGate({"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": []})
        assert gate.cone("a") == frozenset({"a", "b", "c", "d"})

    def test_leaf_node_cone_is_self(self):
        gate = ScopedGate({"a": ["b"], "b": []})
        assert gate.cone("b") == frozenset({"b"})

    def test_unknown_node_cone_is_self(self):
        gate = ScopedGate({"a": ["b"]})
        assert gate.cone("z") == frozenset({"z"})

    def test_cycle_terminates(self):
        gate = ScopedGate({"a": ["b"], "b": ["a"]})
        assert gate.cone("a") == frozenset({"a", "b"})


class TestIsInScope:
    def test_direct_dependency(self):
        gate = ScopedGate({"a": ["b"]})
        assert gate.is_in_scope("a", "b") is True

    def test_transitive_dependency(self):
        gate = ScopedGate({"a": ["b"], "b": ["c"]})
        assert gate.is_in_scope("a", "c") is True

    def test_self_is_in_scope(self):
        gate = ScopedGate({"a": []})
        assert gate.is_in_scope("a", "a") is True

    def test_unrelated_not_in_scope(self):
        gate = ScopedGate({"a": ["b"], "c": ["d"]})
        assert gate.is_in_scope("a", "d") is False

    def test_reverse_direction_not_in_scope(self):
        gate = ScopedGate({"a": ["b"], "b": []})
        assert gate.is_in_scope("b", "a") is False


class TestFromDict:
    def test_factory_creates_equivalent_gate(self):
        edges = {"a": ["b"], "b": ["c"]}
        gate = ScopedGate.from_dict(edges)
        assert gate.cone("a") == frozenset({"a", "b", "c"})
