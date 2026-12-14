"""LeaseManager — breaks No Preemption via TTL-bounded leases."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, cast

import redis
import redis.asyncio as aioredis

from ._lua import load_script
from .exceptions import AcquireTimeout, LeaseExpired, LeaseNotHeld
from .results import LeaseAcquired, LeaseDenied, LeaseReleased, LeaseRenewed, LeaseResult

_ACQUIRE_LUA = load_script("acquire")
_RELEASE_LUA = load_script("release")
_RENEW_LUA = load_script("renew")
_RECORD_HOLD_LUA = load_script("record_hold")
_RELEASE_HOLD_LUA = load_script("release_hold")


def _lease_key(scope: str, resource_id: str) -> str:
    return f"lease:{{{scope}}}:{resource_id}"


def _edges_key(scope: str) -> str:
    return f"wfg:{{{scope}}}:edges"


def _holds_key(scope: str) -> str:
    return f"wfg:{{{scope}}}:holds"


class LeaseManager:
    """Sync lease manager using Redis Lua scripts for atomicity."""

    def __init__(self, client: redis.Redis, scope: str) -> None:
        self._client = client
        self._scope = scope
        self._acquire_sha = cast(str, self._client.script_load(_ACQUIRE_LUA))
        self._release_sha = cast(str, self._client.script_load(_RELEASE_LUA))
        self._renew_sha = cast(str, self._client.script_load(_RENEW_LUA))
        self._record_hold_sha = cast(str, self._client.script_load(_RECORD_HOLD_LUA))
        self._release_hold_sha = cast(str, self._client.script_load(_RELEASE_HOLD_LUA))

    def _now_iso(self) -> str:
        sec, _usec = self._client.time()
        return datetime.fromtimestamp(int(sec), timezone.utc).isoformat()

    def acquire(self, resource_id: str, owner: str, ttl_seconds: int) -> LeaseResult:
        key = _lease_key(self._scope, resource_id)
        result = cast(list[Any], self._client.evalsha(
            self._acquire_sha, 1, key, owner, str(ttl_seconds)
        ))
        status = int(result[0])
        if status == 1:
            fence_token = int(result[3]) if len(result) > 3 else 0
            lk = _lease_key(self._scope, resource_id)
            self._client.evalsha(
                self._record_hold_sha, 1,
                _holds_key(self._scope),
                owner, resource_id, lk,
            )
            return LeaseAcquired(
                resource_id=resource_id,
                owner=owner,
                ttl_seconds=ttl_seconds,
                acquired_at=self._now_iso(),
                fence_token=fence_token,
            )
        return LeaseDenied(
            resource_id=resource_id,
            current_owner=result[1].decode() if isinstance(result[1], bytes) else str(result[1]),
            ttl_remaining=int(result[2]),
        )

    def acquire_blocking(
        self,
        resource_id: str,
        owner: str,
        ttl_seconds: int,
        timeout_seconds: float = 30.0,
        poll_interval: float = 0.5,
    ) -> LeaseAcquired:
        """Poll until lease acquired or timeout. Returns LeaseAcquired with fence_token."""
        deadline = time.monotonic() + timeout_seconds
        last_holder = ""
        while True:
            result = self.acquire(resource_id, owner, ttl_seconds)
            if isinstance(result, LeaseAcquired):
                return result
            if isinstance(result, LeaseDenied):
                last_holder = result.current_owner
            if time.monotonic() >= deadline:
                raise AcquireTimeout(resource_id, owner, timeout_seconds)
            time.sleep(poll_interval)

    def release(self, resource_id: str, owner: str) -> LeaseResult:
        key = _lease_key(self._scope, resource_id)
        result = cast(int, self._client.evalsha(self._release_sha, 1, key, owner))
        if int(result) == 1:
            self._client.evalsha(
                self._release_hold_sha, 2,
                _edges_key(self._scope), _holds_key(self._scope),
                owner, resource_id,
            )
            return LeaseReleased(resource_id=resource_id, owner=owner)
        raise LeaseNotHeld(f"{owner} does not hold lease on {resource_id}")

    def renew(self, resource_id: str, owner: str, ttl_seconds: int) -> LeaseResult:
        key = _lease_key(self._scope, resource_id)
        result = cast(int, self._client.evalsha(
            self._renew_sha, 1, key, owner, str(ttl_seconds)
        ))
        code = int(result)
        if code == 1:
            return LeaseRenewed(
                resource_id=resource_id, owner=owner, new_ttl_seconds=ttl_seconds
            )
        if code == -1:
            raise LeaseExpired(f"Lease on {resource_id} has expired")
        raise LeaseNotHeld(f"{owner} does not hold lease on {resource_id}")


class AsyncLeaseManager:
    """Async lease manager using Redis Lua scripts for atomicity."""

    def __init__(self, client: aioredis.Redis, scope: str) -> None:
        self._client = client
        self._scope = scope
        self._acquire_sha: str | None = None
        self._release_sha: str | None = None
        self._renew_sha: str | None = None
        self._record_hold_sha: str | None = None
        self._release_hold_sha: str | None = None

    async def _ensure_scripts(self) -> None:
        if self._acquire_sha is not None:
            return
        self._acquire_sha = cast(str, await self._client.script_load(_ACQUIRE_LUA))
        self._release_sha = cast(str, await self._client.script_load(_RELEASE_LUA))
        self._renew_sha = cast(str, await self._client.script_load(_RENEW_LUA))
        self._record_hold_sha = cast(str, await self._client.script_load(_RECORD_HOLD_LUA))
        self._release_hold_sha = cast(str, await self._client.script_load(_RELEASE_HOLD_LUA))

    async def _now_iso(self) -> str:
        sec, _usec = await self._client.time()
        return datetime.fromtimestamp(int(sec), timezone.utc).isoformat()

    async def acquire(self, resource_id: str, owner: str, ttl_seconds: int) -> LeaseResult:
        await self._ensure_scripts()
        assert self._acquire_sha is not None
        assert self._record_hold_sha is not None
        key = _lease_key(self._scope, resource_id)
        raw = await self._client.evalsha(  # type: ignore[misc]
            self._acquire_sha, 1, key, owner, str(ttl_seconds)
        )
        result = cast(list[Any], raw)
        status = int(result[0])
        if status == 1:
            fence_token = int(result[3]) if len(result) > 3 else 0
            lk = _lease_key(self._scope, resource_id)
            await self._client.evalsha(  # type: ignore[misc]
                self._record_hold_sha, 1,
                _holds_key(self._scope),
                owner, resource_id, lk,
            )
            return LeaseAcquired(
                resource_id=resource_id,
                owner=owner,
                ttl_seconds=ttl_seconds,
                acquired_at=await self._now_iso(),
                fence_token=fence_token,
            )
        return LeaseDenied(
            resource_id=resource_id,
            current_owner=result[1].decode() if isinstance(result[1], bytes) else str(result[1]),
            ttl_remaining=int(result[2]),
        )

    async def acquire_blocking(
        self,
        resource_id: str,
        owner: str,
        ttl_seconds: int,
        timeout_seconds: float = 30.0,
        poll_interval: float = 0.5,
    ) -> LeaseAcquired:
        """Poll until lease acquired or timeout. Returns LeaseAcquired with fence_token."""
        import asyncio
        deadline = time.monotonic() + timeout_seconds
        last_holder = ""
        while True:
            result = await self.acquire(resource_id, owner, ttl_seconds)
            if isinstance(result, LeaseAcquired):
                return result
            if isinstance(result, LeaseDenied):
                last_holder = result.current_owner
            if time.monotonic() >= deadline:
                raise AcquireTimeout(resource_id, owner, timeout_seconds)
            await asyncio.sleep(poll_interval)

    async def release(self, resource_id: str, owner: str) -> LeaseResult:
        await self._ensure_scripts()
        assert self._release_sha is not None
        assert self._release_hold_sha is not None
        key = _lease_key(self._scope, resource_id)
        raw = await self._client.evalsha(self._release_sha, 1, key, owner)  # type: ignore[misc]
        result = cast(int, raw)
        if int(result) == 1:
            await self._client.evalsha(  # type: ignore[misc]
                self._release_hold_sha, 2,
                _edges_key(self._scope), _holds_key(self._scope),
                owner, resource_id,
            )
            return LeaseReleased(resource_id=resource_id, owner=owner)
        raise LeaseNotHeld(f"{owner} does not hold lease on {resource_id}")

    async def renew(self, resource_id: str, owner: str, ttl_seconds: int) -> LeaseResult:
        await self._ensure_scripts()
        assert self._renew_sha is not None
        key = _lease_key(self._scope, resource_id)
        raw = await self._client.evalsha(  # type: ignore[misc]
            self._renew_sha, 1, key, owner, str(ttl_seconds)
        )
        result = cast(int, raw)
        code = int(result)
        if code == 1:
            return LeaseRenewed(
                resource_id=resource_id, owner=owner, new_ttl_seconds=ttl_seconds
            )
        if code == -1:
            raise LeaseExpired(f"Lease on {resource_id} has expired")
        raise LeaseNotHeld(f"{owner} does not hold lease on {resource_id}")
