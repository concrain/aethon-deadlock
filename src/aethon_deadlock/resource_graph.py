"""ResourceGraph — wait-for graph with atomic DFS cycle detection."""

from __future__ import annotations

import json
from typing import Any, cast

import redis
import redis.asyncio as aioredis

from ._lua import load_script
from .results import CycleCheckResult, CycleFound, NoCycle

_ADD_WAIT_CYCLE_LUA = load_script("add_wait_cycle")
_RELEASE_HOLD_LUA = load_script("release_hold")


def _edges_key(scope: str) -> str:
    return f"wfg:{{{scope}}}:edges"


def _holds_key(scope: str) -> str:
    return f"wfg:{{{scope}}}:holds"


def _parse_cycle_result(result: object) -> CycleCheckResult:
    if isinstance(result, list):
        code = int(result[0])
        if code == 0:
            return NoCycle(edges_checked=0)
        if code == -1:
            return NoCycle(edges_checked=0)
    if isinstance(result, bytes):
        decoded = json.loads(result)
        if isinstance(decoded, list) and len(decoded) >= 2 and decoded[0] == 1:
            cycle = tuple(
                v.decode() if isinstance(v, bytes) else str(v) for v in decoded[1]
            )
            resources: tuple[str, ...] = ()
            return CycleFound(cycle=cycle, resources=resources)
    if isinstance(result, str):
        decoded = json.loads(result)
        if isinstance(decoded, list) and len(decoded) >= 2 and decoded[0] == 1:
            cycle = tuple(str(v) for v in decoded[1])
            return CycleFound(cycle=cycle, resources=())
    return NoCycle(edges_checked=0)


class ResourceGraph:
    """Sync wait-for graph backed by Redis."""

    def __init__(self, client: redis.Redis, scope: str) -> None:
        self._client = client
        self._scope = scope
        self._add_wait_sha = cast(str, self._client.script_load(_ADD_WAIT_CYCLE_LUA))
        self._release_hold_sha = cast(str, self._client.script_load(_RELEASE_HOLD_LUA))

    def add_wait(
        self, waiter: str, holder: str, resource_id: str
    ) -> CycleCheckResult:
        result = self._client.evalsha(
            self._add_wait_sha, 2,
            _edges_key(self._scope), _holds_key(self._scope),
            waiter, holder, resource_id,
        )
        return _parse_cycle_result(result)

    def remove_wait(self, waiter: str, holder: str) -> None:
        edge_key = f"{waiter}->{holder}"
        self._client.hdel(_edges_key(self._scope), edge_key)

    def release_hold(self, holder: str, resource_id: str) -> int:
        result = cast(int, self._client.evalsha(
            self._release_hold_sha, 2,
            _edges_key(self._scope), _holds_key(self._scope),
            holder, resource_id,
        ))
        return int(result)


class AsyncResourceGraph:
    """Async wait-for graph backed by Redis."""

    def __init__(self, client: aioredis.Redis, scope: str) -> None:
        self._client = client
        self._scope = scope
        self._add_wait_sha: str | None = None
        self._release_hold_sha: str | None = None

    async def _ensure_scripts(self) -> None:
        if self._add_wait_sha is not None:
            return
        self._add_wait_sha = cast(str, await self._client.script_load(_ADD_WAIT_CYCLE_LUA))  # type: ignore[misc]
        self._release_hold_sha = cast(str, await self._client.script_load(_RELEASE_HOLD_LUA))  # type: ignore[misc]

    async def add_wait(
        self, waiter: str, holder: str, resource_id: str
    ) -> CycleCheckResult:
        await self._ensure_scripts()
        assert self._add_wait_sha is not None
        raw = await self._client.evalsha(  # type: ignore[misc]
            self._add_wait_sha, 2,
            _edges_key(self._scope), _holds_key(self._scope),
            waiter, holder, resource_id,
        )
        return _parse_cycle_result(raw)

    async def remove_wait(self, waiter: str, holder: str) -> None:
        edge_key = f"{waiter}->{holder}"
        await self._client.hdel(_edges_key(self._scope), edge_key)  # type: ignore[misc]

    async def release_hold(self, holder: str, resource_id: str) -> int:
        await self._ensure_scripts()
        assert self._release_hold_sha is not None
        raw = await self._client.evalsha(  # type: ignore[misc]
            self._release_hold_sha, 2,
            _edges_key(self._scope), _holds_key(self._scope),
            holder, resource_id,
        )
        return int(cast(int, raw))
