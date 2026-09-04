"""Frozen dataclasses for deadlock operation results."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LeaseAcquired:
    resource_id: str
    owner: str
    ttl_seconds: int
    acquired_at: str
    fence_token: int = 0


@dataclass(frozen=True)
class LeaseRenewed:
    resource_id: str
    owner: str
    new_ttl_seconds: int


@dataclass(frozen=True)
class LeaseReleased:
    resource_id: str
    owner: str


@dataclass(frozen=True)
class LeaseDenied:
    resource_id: str
    current_owner: str
    ttl_remaining: int


@dataclass(frozen=True)
class NoCycle:
    edges_checked: int


@dataclass(frozen=True)
class CycleFound:
    cycle: tuple[str, ...]
    resources: tuple[str, ...]


@dataclass(frozen=True)
class DetectionResult:
    deadlocked: bool
    cycle: tuple[str, ...] | None
    leases_checked: int
    expired_leases_cleaned: int


@dataclass(frozen=True)
class LeaseTimeout:
    resource_id: str
    owner: str
    waited_seconds: float
    last_holder: str


LeaseResult = LeaseAcquired | LeaseRenewed | LeaseReleased | LeaseDenied
CycleCheckResult = NoCycle | CycleFound
