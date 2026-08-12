"""DeadlockDetector — composite that coordinates LeaseManager + ResourceGraph."""

from __future__ import annotations

import enum
from contextlib import contextmanager
from typing import Generator

import redis
import redis.asyncio as aioredis

from .exceptions import DeadlockDetected
from .lease import AsyncLeaseManager, LeaseManager
from .resource_graph import AsyncResourceGraph, ResourceGraph
from .results import (
    CycleFound,
    LeaseAcquired,
    LeaseDenied,
    LeaseResult,
)


class Strategy(enum.Enum):
    ABORT = "abort"
    TIMEOUT = "timeout"


class DeadlockDetector:
    """Sync composite: acquire with cycle detection, auto-cleanup on denial."""

    def __init__(
        self,
        client: redis.Redis,
        scope: str,
        strategy: Strategy = Strategy.ABORT,
    ) -> None:
        self._lease = LeaseManager(client, scope)
        self._graph = ResourceGraph(client, scope)
        self._scope = scope
        self._strategy = strategy

    def acquire(
        self, resource_id: str, owner: str, ttl_seconds: int
    ) -> LeaseResult:
        result = self._lease.acquire(resource_id, owner, ttl_seconds)
        if isinstance(result, LeaseAcquired):
            return result
        assert isinstance(result, LeaseDenied)
        check = self._graph.add_wait(owner, result.current_owner, resource_id)
        if isinstance(check, CycleFound):
            self._graph.remove_wait(owner, result.current_owner)
            if self._strategy == Strategy.ABORT:
                raise DeadlockDetected(
                    cycle=check.cycle, resources=check.resources
                )
        return result

    def release(self, resource_id: str, owner: str) -> LeaseResult:
        result = self._lease.release(resource_id, owner)
        self._graph.release_hold(owner, resource_id)
        return result

    @contextmanager
    def acquiring(
        self, resource_id: str, owner: str, ttl_seconds: int
    ) -> Generator[LeaseResult, None, None]:
        _edge_added = False
        result = self._lease.acquire(resource_id, owner, ttl_seconds)
        try:
            if isinstance(result, LeaseDenied):
                check = self._graph.add_wait(
                    owner, result.current_owner, resource_id
                )
                _edge_added = True
                if isinstance(check, CycleFound):
                    self._graph.remove_wait(owner, result.current_owner)
                    _edge_added = False
                    if self._strategy == Strategy.ABORT:
                        raise DeadlockDetected(
                            cycle=check.cycle, resources=check.resources
                        )
            yield result
        finally:
            if _edge_added and isinstance(result, LeaseDenied):
                self._graph.remove_wait(owner, result.current_owner)


class AsyncDeadlockDetector:
    """Async composite: acquire with cycle detection, auto-cleanup on denial."""

    def __init__(
        self,
        client: aioredis.Redis,
        scope: str,
        strategy: Strategy = Strategy.ABORT,
    ) -> None:
        self._lease = AsyncLeaseManager(client, scope)
        self._graph = AsyncResourceGraph(client, scope)
        self._scope = scope
        self._strategy = strategy

    async def acquire(
        self, resource_id: str, owner: str, ttl_seconds: int
    ) -> LeaseResult:
        result = await self._lease.acquire(resource_id, owner, ttl_seconds)
        if isinstance(result, LeaseAcquired):
            return result
        assert isinstance(result, LeaseDenied)
        check = await self._graph.add_wait(
            owner, result.current_owner, resource_id
        )
        if isinstance(check, CycleFound):
            await self._graph.remove_wait(owner, result.current_owner)
            if self._strategy == Strategy.ABORT:
                raise DeadlockDetected(
                    cycle=check.cycle, resources=check.resources
                )
        return result

    async def release(self, resource_id: str, owner: str) -> LeaseResult:
        result = await self._lease.release(resource_id, owner)
        await self._graph.release_hold(owner, resource_id)
        return result
