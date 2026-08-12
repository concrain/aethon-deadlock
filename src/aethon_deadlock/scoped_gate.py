"""Transitive dependency cone — scope utility for reducing check surface."""

from __future__ import annotations


class ScopedGate:
    """Computes which resources are in scope for a given target in a DAG."""

    def __init__(self, edges: dict[str, list[str]]) -> None:
        self._edges = edges

    def cone(self, target: str) -> frozenset[str]:
        visited: set[str] = set()
        stack = [target]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            stack.extend(self._edges.get(node, []))
        return frozenset(visited)

    def is_in_scope(self, target: str, resource: str) -> bool:
        return resource in self.cone(target)

    @classmethod
    def from_dict(cls, edges: dict[str, list[str]]) -> ScopedGate:
        return cls(edges)
