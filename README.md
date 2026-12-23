# aethon-deadlock

Stateless deadlock prevention and detection for actors coordinating over shared resources in Redis: TTL leases with fencing tokens, a wait-for graph with cycle detection, a resource ordering, and fenced writes that reject stale holders. Every mutation is one atomic Lua script. Sync and async.

![Python 3.13](https://img.shields.io/badge/python-3.13-blue) ![pixi](https://img.shields.io/badge/built%20with-pixi-yellow) ![MIT](https://img.shields.io/badge/license-MIT-green)

## What this solves

Two workers, two resources, each holding one and waiting for the other: the system stops and nothing reports it. Add a third failure mode — a worker that stalls, loses its lease, wakes up and writes anyway — and you have the classic distributed-lock bugs. This package gives you one primitive per cause: leases that expire (no indefinite holding), a wait-for graph that detects the cycle at acquire time, a total ordering that prevents the cycle, and monotonic fence tokens so a resurrected stale holder cannot overwrite a newer one.

## Install

```toml
# pixi.toml
[pypi-dependencies]
aethon-deadlock = { path = "../deadlock", editable = true }
```

Part of the [aethon sidecar family](https://github.com/concrain/aethon-chassis); the chassis README has a one-command bootstrap that clones every package into the expected layout. Needs a Redis client; keys are hash-tagged by scope so they co-locate on a Redis Cluster slot.

## Quick start

```python
import redis
from aethon_deadlock import DeadlockDetector, Strategy, LeaseAcquired, DeadlockDetected

r = redis.Redis()
detector = DeadlockDetector(r, scope="billing", strategy=Strategy.ABORT)

with detector.acquiring("invoice-42", owner="worker-1", ttl_seconds=30) as result:
    if isinstance(result, LeaseAcquired):
        do_work(fence_token=result.fence_token)
    # a LeaseDenied means someone else holds it; DeadlockDetected is raised if waiting would form a cycle
```

Waiting instead of giving up:

```python
from aethon_deadlock import LeaseManager, AcquireTimeout

mgr = LeaseManager(r, scope="billing")
try:
    lease = mgr.acquire_blocking("invoice-42", "worker-1", ttl_seconds=60,
                                 timeout_seconds=300, poll_interval=0.5)
except AcquireTimeout:
    ...
```

Writing only if you still own the lease:

```python
from aethon_deadlock import FencedWriter, StaleFenceError

writer = FencedWriter(r, scope="billing")
try:
    writer.write("invoice-42", "invoice:42", fence_token=lease.fence_token,
                 fields={"status": "paid"})
except StaleFenceError as e:
    print(e.presented_token, e.current_token)   # a newer holder exists; drop the write
```

## How it works

```mermaid
flowchart TD
    acq["detector.acquire(resource, owner, ttl)"] --> lease["acquire.lua · SET NX + TTL · INCR fence"]
    lease -- free, or same owner --> got["LeaseAcquired(fence_token)"]
    lease -- held by another --> edge["add_wait_cycle.lua · add wait edge · DFS"]
    edge -- no cycle --> denied["LeaseDenied → retry / block"]
    edge -- cycle --> strat{Strategy}
    strat -- ABORT --> boom[DeadlockDetected]
    strat -- TIMEOUT --> denied
```

Fencing, the part that makes the leases safe:

```mermaid
flowchart TD
    a["A acquires · fence 5"] --> stall["A stalls · TTL expires"]
    stall --> b["B acquires · fence 6"]
    b --> bw["B fenced_write(6) · accepted"]
    bw --> aw["A wakes · fenced_write(5)"]
    aw --> rej["rejected: 5 < 6"]
```

The fence counter never expires, so tokens are monotonic for the life of the key. A re-acquire by the same owner refreshes the TTL and returns a new token, which stops a retried workflow from deadlocking on itself. `acquire_blocking` polls; it guarantees you eventually get the lease or a timeout, not FIFO fairness.

## API

| Symbol | Kind | Notes |
|---|---|---|
| `DeadlockDetector(redis, scope, strategy)` | class | `acquire`, `acquiring` (context manager), `release`; lease + wait-for graph together |
| `LeaseManager(redis, scope)` | class | `acquire`, `acquire_blocking`, `renew`, `release` |
| `FencedWriter(redis, scope)` | class | `write(lease_key, target_hash, fence_token, fields)` |
| `ResourceGraph(redis, scope)` | class | wait-for graph on its own: add edge + cycle check, `CycleFound` / `NoCycle` |
| `ResourceOrder(order)` | class | total ordering of resources; raises `AcquisitionOrderViolation` when acquired out of order |
| `ScopedGate` | class | transitive closure over a DAG of scopes; small utility |
| `Strategy` | enum | `ABORT` raises on a cycle; `TIMEOUT` returns `LeaseDenied` |
| results | dataclasses | `LeaseAcquired(fence_token)`, `LeaseDenied`, `LeaseRenewed`, `LeaseReleased`, `LeaseTimeout`, `CycleFound`, `NoCycle` |
| exceptions | | `DeadlockDetected`, `AcquireTimeout`, `StaleFenceError`, `LeaseExpired`, `LeaseNotHeld`, `AcquisitionOrderViolation`; all subclass `DeadlockError` / `LeaseError` |

Every class has an `Async…` twin with the same methods.

## Which primitive for which problem

| Deadlock condition | Primitive |
|---|---|
| hold with no preemption | `LeaseManager`: TTL expiry, owner-guarded release |
| circular wait, detect it | `ResourceGraph` / `DeadlockDetector`: wait-for graph + DFS in Lua |
| circular wait, prevent it | `ResourceOrder` |
| contention without starvation | `LeaseManager.acquire_blocking` |
| stale writer after lease loss | `FencedWriter` |

## CLI

`python -m aethon_deadlock acquire <scope> <resource> <owner> <ttl> [--blocking --timeout 300 --poll-interval 0.5]` prints `ACQUIRED:<fence>` (exit 0), `DENIED:<owner>` (2), or `TIMEOUT` (5), for shell scripts that need a lock. `python -m aethon_deadlock --check --scope <scope>` scans for orphaned leases.

## Development

```bash
pixi install
pixi run test        # pytest against fakeredis[lua], coverage gate
pixi run lint        # ruff
pixi run typecheck   # pyright
```

## License

MIT. See [LICENSE](LICENSE).
