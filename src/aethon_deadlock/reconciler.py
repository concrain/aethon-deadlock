"""Lease orphan detection and cleanup via HeartbeatLoop (ADR-093)."""

from __future__ import annotations

import sys
from typing import Any

import redis as _redis

from aethon.heartbeat import HeartbeatLoop

from .lease import LeaseManager, _holds_key, _lease_key
from .exceptions import LeaseNotHeld


class LeaseScanner:
    """The held leases of a scope, from the holds hash, with their owner metadata."""

    def __init__(self, client: _redis.Redis) -> None:
        self._client = client

    def scan(self, scope: str) -> list[dict[str, Any]]:
        prefix = _lease_key(scope, "")
        items: list[dict[str, Any]] = []
        holds = self._client.hgetall(_holds_key(scope))
        seen: set[str] = set()
        for lease_key in holds.values():
            key_str = lease_key.decode() if isinstance(lease_key, bytes) else str(lease_key)
            if key_str in seen or key_str.endswith(":fence"):
                continue
            seen.add(key_str)
            key = key_str
            resource = key_str[len(prefix):]
            owner_raw = self._client.get(key)
            if owner_raw is None:
                print(f"lease-scan: skipping {key_str} (no value)", file=sys.stderr)
                continue
            owner = owner_raw.decode() if isinstance(owner_raw, bytes) else str(owner_raw)
            ttl = self._client.ttl(key)
            items.append({
                "key": key_str,
                "owner": owner,
                "resource": resource,
                "scope": scope,
                "ttl": ttl,
            })
        return items


class WorkflowLeaseReconciler(HeartbeatLoop[dict[str, Any]]):
    """Detect and release orphaned workflow leases."""

    def __init__(
        self,
        scanner: LeaseScanner,
        lease_manager: LeaseManager,
        client: _redis.Redis,
        scope: str,
        liveness_pattern: str,
    ) -> None:
        self._scanner = scanner
        self._lease_manager = lease_manager
        self._client = client
        self._scope = scope
        self._liveness_pattern = liveness_pattern

    async def fetch_items(self) -> list[dict[str, Any]]:
        return self._scanner.scan(self._scope)

    async def is_done(self, item: dict[str, Any]) -> bool:
        key = self._liveness_pattern.format(owner=item["owner"])
        return bool(self._client.exists(key))

    async def take_action(self, item: dict[str, Any]) -> None:
        try:
            self._lease_manager.release(item["resource"], item["owner"])
        except LeaseNotHeld:
            print(
                f"lease-reconciler: {item['owner']} does not hold {item['resource']} (already released)",
                file=sys.stderr,
            )

    def on_error(self, item: dict[str, Any], exc: Exception) -> None:
        print(f"lease-reconciler error on {item!r}: {exc}", file=sys.stderr)
