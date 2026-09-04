---
module: infra/sidecar/deadlock
type: library
owner: god-node
depends: [infra/sidecar/heartbeat]
consumers: [infra/sidecar/chassis]
related: [brain:rule:test-coverage-gates, brain:arch:distributed-patterns]
last-verified: 2026-09-02T23:45:00Z
---

# aethon-deadlock

Deadlock prevention and detection primitives -- one per Coffman condition.

## What breaks without this?

Without this package, any system that coordinates multiple actors over shared Redis-backed resources has no structural defense against deadlock. Actors can hold leases indefinitely (no preemption), acquire resources in arbitrary order (circular wait), and never discover that they are stuck. The drift-check gate (ADR-093) was the first consumer -- it needed lease-based mutual exclusion with cycle detection to prevent hook deadlocks during multi-repo changes.

## Install

```toml
# pixi.toml
[pypi-dependencies]
aethon-deadlock = { path = "../deadlock", editable = true }
```

Or via chassis:

```python
from aethon_chassis import DeadlockDetector, Strategy
```

## Usage

```python
import redis
from aethon_deadlock import DeadlockDetector, Strategy, DeadlockDetected

client = redis.Redis()
detector = DeadlockDetector(client, scope="my-workflow", strategy=Strategy.ABORT)

# Acquire with automatic cycle detection
result = detector.acquire("resource-a", "actor-1", ttl_seconds=30)

# Context manager auto-cleans wait edges on exit
with detector.acquiring("resource-b", "actor-1", ttl_seconds=30) as result:
    if isinstance(result, LeaseAcquired):
        do_work()

# Release cleans lease + hold records + wait edges
detector.release("resource-a", "actor-1")
```

## Lease Reconciler (orphan cleanup)

```python
import redis
from aethon_deadlock.reconciler import LeaseScanner, WorkflowLeaseReconciler
from aethon_deadlock import LeaseManager

client = redis.Redis.from_url(os.environ["GITLAB_REDIS_URL"])
scanner = LeaseScanner(client)
lease_mgr = LeaseManager(client, "wf:plan")

reconciler = WorkflowLeaseReconciler(
    scanner=scanner,
    lease_manager=lease_mgr,
    client=client,
    scope="wf:plan",
    liveness_pattern="wf:plan:{owner}:_meta",
)
result = reconciler.run_once_sync()
```

CLI: `pixi run -e dev python -m aethon_deadlock --check --scope wf:plan`

Shell bridge: `brain/scripts/lease-scan.sh --check --scope wf:plan`

## How it works

```mermaid
graph TD
    SVC["Service / Hook / Workflow"]
    SVC -->|"acquire / release"| DET["DeadlockDetector<br/>(composite)"]

    DET --> LM["LeaseManager<br/>SETNX + TTL via Lua"]
    DET --> RG["ResourceGraph<br/>Wait-for-graph + DFS via Lua"]

    subgraph reconciler["Lease orphan cleanup"]
        REC["WorkflowLeaseReconciler<br/>HeartbeatLoop subclass"]
        LS["LeaseScanner<br/>SCAN + GET owner"]
        REC --> LS
        REC --> LM
    end

    subgraph primitives["Standalone primitives"]
        RO["ResourceOrder<br/>Dijkstra ordering<br/>(prevents circular wait)"]
        SG["ScopedGate<br/>DAG transitive closure<br/>(scope utility)"]
    end

    subgraph lua["Lua scripts (atomic in Redis)"]
        ACQ["acquire.lua<br/>SETNX + re-entrant"]
        REL["release.lua<br/>owner-guarded DEL"]
        REN["renew.lua<br/>owner-guarded EXPIRE"]
        AWC["add_wait_cycle.lua<br/>edge + DFS + liveness"]
        RH["record_hold.lua<br/>HSET holder mapping"]
        RLH["release_hold.lua<br/>HDEL + edge cleanup"]
    end

    LM --> ACQ
    LM --> REL
    LM --> REN
    LM --> RH
    RG --> AWC
    RG --> RLH
```

## Lease lifecycle

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> Held : acquire(owner, ttl)
    Held --> Held : acquire(same owner) — re-entrant refresh
    Held --> Held : renew(owner, ttl)
    Held --> Free : release(owner)
    Held --> Free : TTL expires
    Held --> Denied : acquire(different owner)
    Denied --> [*]
```

Re-entrant acquire (ADR-104): when the same owner re-acquires a lease it already holds, `acquire.lua` refreshes the TTL and returns ACQUIRED. This follows the standard Redis distributed lock pattern (`SET NX` with owner comparison) and prevents false self-deadlocks when deterministic-ID workflows retry after session death.

## Coffman condition mapping

| Condition | Primitive | Mechanism |
|-----------|-----------|-----------|
| No preemption | `LeaseManager` | TTL-based leases auto-expire; owner-guarded release |
| Circular wait (detection) | `ResourceGraph` | Wait-for-graph with atomic DFS in Lua |
| Circular wait (prevention) | `ResourceOrder` | Dijkstra total ordering on resources |
| Mutual exclusion | `LeaseManager` | SETNX provides atomic mutual exclusion |

## Key design decisions

- **Lua SSOT**: All Redis mutations are atomic Lua scripts in `src/aethon_deadlock/lua/`. Python loads them via `importlib.resources`.
- **Scope-tagged keys**: All keys use `{scope}` hash tag for Redis Cluster slot co-location.
- **Re-entrant acquire**: Same owner re-acquiring refreshes TTL and returns ACQUIRED (ADR-104). Prevents false self-deadlocks with deterministic workflow IDs. Belt-and-suspenders: `add_wait_cycle.lua` guards against self-loop edges.
- **Re-check-on-denial**: After `LeaseDenied`, `DeadlockDetector.acquire()` adds a wait edge and runs DFS -- catches TOCTOU races.
- **Strategy enum**: `ABORT` raises `DeadlockDetected` on cycle; `TIMEOUT` returns `LeaseDenied` (caller decides).
- **Sync + Async**: Every class has both sync and async variants.

## References

- ADR-093: Scoped drift-check gate (first consumer)
- ADR-104: Re-entrant lease acquisition
- Drift-check Leg BE: enforces lifecycle invariants (re-entrant acquire, self-loop guard, try/finally pairing)
