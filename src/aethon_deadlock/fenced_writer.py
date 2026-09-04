"""FencedWriter — atomic writes guarded by fence tokens."""

from __future__ import annotations

from typing import Any, cast

import redis
import redis.asyncio as aioredis

from ._lua import load_script
from .exceptions import StaleFenceError

_FENCED_WRITE_LUA = load_script("fenced_write")


class FencedWriter:
    """Sync fenced writer — rejects writes with stale fence tokens."""

    def __init__(self, client: redis.Redis) -> None:
        self._client = client
        self._sha = cast(str, self._client.script_load(_FENCED_WRITE_LUA))

    def write(
        self,
        lease_key: str,
        target_key: str,
        fence_token: int,
        fields: dict[str, str],
    ) -> bool:
        args: list[str] = [str(fence_token)]
        for k, v in fields.items():
            args.extend([k, v])
        result = cast(list[Any], self._client.evalsha(
            self._sha, 2, lease_key, target_key, *args
        ))
        status = int(result[0])
        if status == 1:
            return True
        raise StaleFenceError(fence_token, int(result[1]))


class AsyncFencedWriter:
    """Async fenced writer — rejects writes with stale fence tokens."""

    def __init__(self, client: aioredis.Redis) -> None:
        self._client = client
        self._sha: str | None = None

    async def _ensure_script(self) -> None:
        if self._sha is not None:
            return
        self._sha = cast(str, await self._client.script_load(_FENCED_WRITE_LUA))

    async def write(
        self,
        lease_key: str,
        target_key: str,
        fence_token: int,
        fields: dict[str, str],
    ) -> bool:
        await self._ensure_script()
        assert self._sha is not None
        args: list[str] = [str(fence_token)]
        for k, v in fields.items():
            args.extend([k, v])
        raw = await self._client.evalsha(  # type: ignore[misc]
            self._sha, 2, lease_key, target_key, *args
        )
        result = cast(list[Any], raw)
        status = int(result[0])
        if status == 1:
            return True
        raise StaleFenceError(fence_token, int(result[1]))
