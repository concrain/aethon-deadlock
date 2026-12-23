---
module: infra/sidecar/deadlock
type: library
owner: god-node
depends: [infra/sidecar/heartbeat]
consumers: [infra/sidecar/chassis]
related: [rules:rule:test-coverage-gates, knowledge:arch:distributed-patterns]
last-verified: 2026-12-21T12:00:39Z
---

# aethon-deadlock

Deadlock prevention and detection primitives -- one per Coffman condition.

## What breaks without this?

Without this package, any system that coordinates multiple actors over shared Redis-backed resources has no structural defense against deadlock. Actors can hold leases indefinitely (no preemption), acquire resources in arbitrary order (circular wait), and never discover that they are stuck. The drift-check gate (ADR-093) was the first consumer -- it needed lease-based mutual exclusion with cycle detection to prevent hook deadlocks during multi-repo changes.

## Install

This package is part of the aethon sidecar family. Clone it beside the other packages with the one-command bootstrap in the [aethon-chassis README](https://github.com/concrain/aethon-chassis#workspace-layout), then add it to your `pixi.toml` as a path dependency:

```toml
[pypi-dependencies]
aethon-deadlock = { path = "../deadlock", editable = true }
```

Or take it through the chassis, which re-exports every sidecar from one install:

```toml
[pypi-dependencies]
aethon-chassis = { path = "../chassis", editable = true }
```

Source: https://github.com/concrain/aethon-deadlock

## Usage

### Try-once acquire (sequential context)

```python
import redis
from aethon_deadlock import DeadlockDetector, Strategy, DeadlockDetected

client = redis.Redis()
detector = DeadlockDetector(client, scope="my-workflow", strategy=Strategy.ABORT)

# Acquire with automatic cycle detection — returns LeaseAcquired with fence_token
result = detector.acquire("resource-a", "actor-1", ttl_seconds=30)

# Context manager auto-cleans wait edges on exit
with detector.acquiring("resource-b", "actor-1", ttl_seconds=30) as result:
    if isinstance(result, LeaseAcquired):
        do_work()

# Release cleans lease + hold records + wait edges
detector.release("resource-a", "actor-1")
```

### Blocking acquire (parallel/contention context)

```python
from aethon_deadlock import LeaseManager, AcquireTimeout

client = redis.Redis()
mgr = LeaseManager(client, scope="my-workflow")

# Poll until acquired or timeout — NOT FIFO, guarantees liveness not ordering
try:
    result = mgr.acquire_blocking("shared-resource", "actor-1", ttl_seconds=60,
                                   timeout_seconds=300, poll_interval=0.5)
    print(f"Acquired with fence token: {result.fence_token}")
except AcquireTimeout:
    print("Timed out waiting for resource")
```

### Fenced writes (stale-write prevention)

```python
from aethon_deadlock import FencedWriter, StaleFenceError

writer = FencedWriter(client, scope="my-workflow")

# Write only succeeds if fence_token >= current token on the lease
try:
    writer.write("lease-key", "target-hash", fence_token=42,
                 fields={"status": "complete", "result": "ok"})
except StaleFenceError as e:
    print(f"Stale: presented={e.presented_token}, current={e.current_token}")
```

### CLI acquire subcommand

```bash
# Try-once acquire
pixi run -e dev python -m aethon_deadlock acquire my-scope my-resource my-owner 60
# Output: ACQUIRED:<fence_token> (exit 0) or DENIED:<current_owner> (exit 2)

# Blocking acquire
pixi run -e dev python -m aethon_deadlock acquire my-scope my-resource my-owner 60 \
    --blocking --timeout 300 --poll-interval 0.5
# Output: ACQUIRED:<fence_token> (exit 0) or TIMEOUT (exit 5)
```

Shell bridge: `brain/scripts/deadlock-acquire.sh [--wait <timeout>] <scope> <resource> <owner> <ttl>`

## Lease Reconciler (orphan cleanup)

```python
import redis
from aethon_deadlock.reconciler import LeaseScanner, WorkflowLeaseReconciler
from aethon_deadlock import LeaseManager

client = redis.Redis.from_url(os.environ["GITLAB_REDIS_URL"])
scanner = LeaseScanner(client)
lease_mgr = LeaseManager(client, "<scope>")

reconciler = WorkflowLeaseReconciler(
    scanner=scanner,
    lease_manager=lease_mgr,
    client=client,
    scope="<scope>",
    liveness_pattern="<key pattern with {owner}>",
)
result = reconciler.run_once_sync()
```

CLI: `pixi run -e dev python -m aethon_deadlock --check --scope <scope> --liveness-pattern <pattern|none>`

Shell bridge: `brain/state/lease-scan.sh --check` (scope and liveness pattern from the brain key registry)

## How it works

```mermaid
graph TD
    SVC["Service / Hook / Workflow"]
    SVC -->|"acquire / release"| DET["DeadlockDetector<br/>(composite)"]
    SVC -->|"acquire_blocking"| LM
    SVC -->|"fenced write"| FW["FencedWriter<br/>atomic stale-token rejection"]

    DET --> LM["LeaseManager<br/>SETNX + TTL + fence token via Lua"]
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
        ACQ["acquire.lua<br/>SETNX + re-entrant + INCR fence"]
        REL["release.lua<br/>owner-guarded DEL"]
        REN["renew.lua<br/>owner-guarded EXPIRE"]
        AWC["add_wait_cycle.lua<br/>edge + DFS + liveness"]
        RH["record_hold.lua<br/>HSET holder mapping"]
        RLH["release_hold.lua<br/>HDEL + edge cleanup"]
        FWL["fenced_write.lua<br/>fence-guarded HSET"]
    end

    LM --> ACQ
    LM --> REL
    LM --> REN
    LM --> RH
    FW --> FWL
    RG --> AWC
    RG --> RLH
```

## Lease lifecycle

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> Held : acquire(owner, ttl) → fence_token N
    Held --> Held : acquire(same owner) → fence_token N+1 (re-entrant)
    Held --> Held : renew(owner, ttl)
    Held --> Free : release(owner)
    Held --> Free : TTL expires
    Held --> Denied : acquire(different owner)
    Held --> Waiting : acquire_blocking(different owner)
    Denied --> [*]
    Waiting --> Waiting : poll (sleep interval)
    Waiting --> Held : lease freed → acquire → fence_token M
    Waiting --> TimedOut : timeout exceeded
    TimedOut --> [*]
```

Re-entrant acquire (ADR-104): when the same owner re-acquires a lease it already holds, `acquire.lua` refreshes the TTL and returns ACQUIRED with a new fence token. This follows the standard Redis distributed lock pattern (`SET NX` with owner comparison) and prevents false self-deadlocks when deterministic-ID workflows retry after session death.

## Blocking acquire flow

```mermaid
sequenceDiagram
    participant C as Caller
    participant LM as LeaseManager
    participant R as Redis (acquire.lua)

    C->>LM: acquire_blocking(resource, owner, ttl, timeout)
    LM->>R: acquire(resource, owner, ttl)
    R-->>LM: DENIED (different holder)
    Note over LM: sleep(poll_interval)
    LM->>R: acquire(resource, owner, ttl)
    R-->>LM: DENIED (still held)
    Note over LM: sleep(poll_interval)
    LM->>R: acquire(resource, owner, ttl)
    R-->>LM: ACQUIRED + fence_token
    LM-->>C: LeaseAcquired(fence_token=N)

    Note over C,R: If timeout exceeded before acquire succeeds:
    LM--xC: raises AcquireTimeout
```

## Fencing token flow

```mermaid
sequenceDiagram
    participant A as Agent A (lease holder)
    participant R as Redis
    participant B as Agent B (new holder)

    A->>R: acquire("res", "A", 60)
    R-->>A: ACQUIRED, fence_token=5
    Note over A: starts work...
    Note over A: lease TTL expires (A stalled)
    B->>R: acquire("res", "B", 60)
    R-->>B: ACQUIRED, fence_token=6
    B->>R: fenced_write(fence=6, {status: "done"})
    R-->>B: OK (6 >= 6)
    Note over A: A wakes up, tries to write
    A->>R: fenced_write(fence=5, {status: "done"})
    R-->>A: REJECTED (5 < 6 = stale)
```

## Coffman condition mapping

| Condition | Primitive | Mechanism |
|-----------|-----------|-----------|
| No preemption | `LeaseManager` | TTL-based leases auto-expire; owner-guarded release |
| Circular wait (detection) | `ResourceGraph` | Wait-for-graph with atomic DFS in Lua |
| Circular wait (prevention) | `ResourceOrder` | Dijkstra total ordering on resources |
| Mutual exclusion | `LeaseManager` | SETNX provides atomic mutual exclusion |
| Contention (liveness) | `LeaseManager.acquire_blocking()` | Poll-wait with timeout; guarantees eventual acquisition |
| Stale writes | `FencedWriter` | Monotonic fence token rejects writes from expired holders |

## Key design decisions

- **Lua SSOT**: All Redis mutations are atomic Lua scripts in `src/aethon_deadlock/lua/`. Python loads them via `importlib.resources`.
- **Scope-tagged keys**: All keys use `{scope}` hash tag for Redis Cluster slot co-location.
- **Re-entrant acquire**: Same owner re-acquiring refreshes TTL and returns ACQUIRED (ADR-104). Prevents false self-deadlocks with deterministic workflow IDs. Belt-and-suspenders: `add_wait_cycle.lua` guards against self-loop edges.
- **Fence token monotonicity**: `acquire.lua` INCRs a persistent `{key}:fence` counter on every successful acquire. No EXPIRE on the fence key — if it expired and restarted from 1, an old holder with token=N could bypass the `presented < current` check in `fenced_write.lua`.
- **Polling, not FIFO**: `acquire_blocking()` uses `time.sleep(poll_interval)` between acquire attempts. Ordering among concurrent waiters is non-deterministic. The guarantee is liveness within timeout, not fairness.
- **Re-check-on-denial**: After `LeaseDenied`, `DeadlockDetector.acquire()` adds a wait edge and runs DFS -- catches TOCTOU races.
- **Strategy enum**: `ABORT` raises `DeadlockDetected` on cycle; `TIMEOUT` returns `LeaseDenied` (caller decides).
- **Sync + Async**: Every class has both sync and async variants.
- **Shell bridge (§49)**: `deadlock-acquire.sh` is a thin pass-through to the Python CLI. `--wait <timeout>` delegates to `acquire_blocking()` — no bash-level retry loop (§22 SSOT).

## Exit codes (CLI + shell bridge)

| Code | Meaning |
|------|---------|
| 0 | Acquired (output: `ACQUIRED:<fence_token>`) |
| 2 | Denied — different owner holds the lease (try-once only) |
| 3 | Deadlock detected |
| 4 | Stale lease |
| 5 | Timeout — blocking acquire waited full duration |

## References

- ADR-093: Scoped drift-check gate (first consumer)
- ADR-104: Re-entrant lease acquisition + fencing tokens
- Drift-check Leg BE: enforces lifecycle invariants (re-entrant acquire, self-loop guard, try/finally pairing)
- Drift-check Leg BF: enforces adoption patterns (blocking in parallel, fence token usage, no ad-hoc retry)

## License

MIT. See [LICENSE](LICENSE).
