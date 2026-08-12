"""Dijkstra resource ordering — breaks circular wait via prevention."""

from __future__ import annotations

from .exceptions import AcquisitionOrderViolation


class ResourceOrder:
    """Total ordering on resources. Acquiring in ascending rank prevents cycles."""

    def __init__(self, ordering: dict[str, int] | list[str]) -> None:
        if isinstance(ordering, list):
            self._ranks = {resource: i for i, resource in enumerate(ordering)}
        else:
            self._ranks = dict(ordering)

    def validate_acquisition(self, resource_id: str, held: frozenset[str]) -> None:
        target_rank = self.rank(resource_id)
        for h in held:
            if self.rank(h) >= target_rank:
                violators = frozenset(r for r in held if self.rank(r) >= target_rank)
                raise AcquisitionOrderViolation(resource_id, violators)

    def rank(self, resource_id: str) -> int:
        return self._ranks[resource_id]

    def sort(self, resource_ids: list[str]) -> list[str]:
        return sorted(resource_ids, key=self.rank)
