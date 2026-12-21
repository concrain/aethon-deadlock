# Changelog

All notable changes to aethon-deadlock will be documented in this file.

## [Unreleased]

## [0.4.4] — 2026-12-21

system-refactor: README links on the renamed keys


## [0.4.3] — 2026-12-21

system-refactor: lint clean


## [0.4.2] — 2026-12-21

system-refactor: the dead last_holder gone


## [0.4.1] — 2026-12-21

system-refactor: the keys in the session context, one builder each


## [0.4.0] — 2026-12-15

phase 5: the holds hash is the lease list; no scan


## [0.3.0] — 2026-12-14

### Changed

- `scan` takes `--scope` and `--liveness-pattern` explicitly (no brain defaults); `acquired_at` is Redis server time; the lease key shape lives in `lease.py` alone.

## [0.2.0] — 2026-12-14

### Added

- `aethon-deadlock` entry point; `release` subcommand; `acquire` reports `DEADLOCK:<cycle>` (exit 3).

## [0.1.0] - 2026-08-12

### Added

- LeaseManager + AsyncLeaseManager: TTL-bounded leases via atomic Lua scripts (SETNX + PEXPIRE)
- ResourceGraph + AsyncResourceGraph: wait-for-graph with atomic DFS cycle detection in Lua
- ResourceOrder: Dijkstra total ordering for circular wait prevention
- ScopedGate: DAG transitive closure for scope-based resource gating
- DeadlockDetector + AsyncDeadlockDetector: composite with re-check-on-denial TOCTOU fix
- Strategy enum: ABORT (raises DeadlockDetected) and TIMEOUT (returns LeaseDenied)
- acquiring() context manager: auto-cleans dangling wait edges on exit
- Scope-tagged Redis keys with hash tags for Cluster slot co-location
- 6 atomic Lua scripts: acquire, release, renew, record_hold, release_hold, add_wait_cycle
- Shell wrappers: deadlock-acquire.sh, deadlock-release.sh (brain/scripts/)
- Chassis re-exports via aethon-chassis v1.3.0
- 88 tests, 98.29% coverage
