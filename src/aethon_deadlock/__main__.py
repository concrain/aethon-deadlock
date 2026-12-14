"""CLI entry point: aethon-deadlock [scan|acquire|release] [options]."""

from __future__ import annotations

import argparse
import os
import sys

import redis

from .exceptions import AcquireTimeout, LeaseNotHeld
from .lease import LeaseManager
from .reconciler import LeaseScanner, WorkflowLeaseReconciler
from .resource_graph import ResourceGraph
from .results import CycleFound, LeaseAcquired


def _cmd_scan(args: argparse.Namespace) -> int:
    url = os.environ["GITLAB_REDIS_URL"]
    client = redis.Redis.from_url(url, decode_responses=False)
    scanner = LeaseScanner(client)

    if args.check:
        items = scanner.scan(args.scope)
        if not items:
            return 0
        if args.liveness_pattern == "none":
            for item in items:
                print(
                    f"LEASE scope={item['scope']} resource={item['resource']} "
                    f"owner={item['owner']} ttl={item['ttl']}"
                )
            return 0
        for item in items:
            liveness_key = args.liveness_pattern.format(owner=item["owner"])
            alive = bool(client.exists(liveness_key))
            if not alive:
                print(
                    f"ORPHAN scope={item['scope']} resource={item['resource']} "
                    f"owner={item['owner']} ttl={item['ttl']}"
                )
        return 2 if any(
            not client.exists(args.liveness_pattern.format(owner=i["owner"]))
            for i in items
        ) else 0

    lease_mgr = LeaseManager(client, args.scope)
    reconciler = WorkflowLeaseReconciler(
        scanner=scanner,
        lease_manager=lease_mgr,
        client=client,
        scope=args.scope,
        liveness_pattern=args.liveness_pattern,
    )
    result = reconciler.run_once_sync()
    if result.errors > 0:
        print(f"lease-reconciler: {result.errors} error(s) during cleanup", file=sys.stderr)
        return 1
    return 0


def _cmd_acquire(args: argparse.Namespace) -> int:
    url = os.environ["GITLAB_REDIS_URL"]
    client = redis.Redis.from_url(url, decode_responses=False)
    mgr = LeaseManager(client, args.scope)

    try:
        if args.blocking:
            result = mgr.acquire_blocking(
                args.resource_id,
                args.owner,
                args.ttl,
                timeout_seconds=args.timeout,
                poll_interval=args.poll_interval,
            )
        else:
            result = mgr.acquire(args.resource_id, args.owner, args.ttl)
    except AcquireTimeout:
        print("TIMEOUT")
        return 5

    if isinstance(result, LeaseAcquired):
        print(f"ACQUIRED:{result.fence_token}")
        return 0

    cycle = ResourceGraph(client, args.scope).add_wait(args.owner, result.current_owner, args.resource_id)
    if isinstance(cycle, CycleFound):
        ResourceGraph(client, args.scope).remove_wait(args.owner, result.current_owner)
        print("DEADLOCK:" + "->".join(cycle.cycle))
        return 3
    print(f"DENIED:{result.current_owner}")
    return 2


def _cmd_release(args: argparse.Namespace) -> int:
    client = redis.Redis.from_url(os.environ["GITLAB_REDIS_URL"], decode_responses=False)
    try:
        LeaseManager(client, args.scope).release(args.resource_id, args.owner)
    except LeaseNotHeld:
        print("NOT_HELD")
        return 2
    print("RELEASED")
    return 0


_SUBCOMMANDS = {"scan", "acquire", "release"}


def main(argv: list[str] | None = None) -> int:
    raw = argv if argv is not None else sys.argv[1:]
    if not raw or raw[0] not in _SUBCOMMANDS:
        raw = ["scan"] + list(raw)

    parser = argparse.ArgumentParser(description="Deadlock prevention CLI")
    sub = parser.add_subparsers(dest="command")

    scan_p = sub.add_parser("scan", help="Scan and release orphaned workflow leases")
    scan_p.add_argument("--check", action="store_true", help="Report orphans without releasing")
    scan_p.add_argument("--scope", default="wf:plan", help="Lease scope to scan (default: wf:plan)")
    scan_p.add_argument(
        "--liveness-pattern",
        default="wf:plan:{owner}:_meta",
        help="Redis key pattern for liveness check",
    )

    acq_p = sub.add_parser("acquire", help="Acquire a lease")
    acq_p.add_argument("scope", help="Lease scope (e.g. drift-check)")
    acq_p.add_argument("resource_id", help="Resource to acquire")
    acq_p.add_argument("owner", help="Actor acquiring the lease")
    acq_p.add_argument("ttl", type=int, help="Lease TTL in seconds")
    acq_p.add_argument("--blocking", action="store_true", help="Poll until acquired or timeout")
    acq_p.add_argument("--timeout", type=float, default=30.0, help="Blocking timeout in seconds")
    acq_p.add_argument("--poll-interval", type=float, default=0.5, help="Poll interval in seconds")

    rel_p = sub.add_parser("release", help="Release a lease")
    rel_p.add_argument("scope", help="Lease scope")
    rel_p.add_argument("resource_id", help="Resource to release")
    rel_p.add_argument("owner", help="Actor releasing the lease")

    args = parser.parse_args(raw)

    if args.command == "acquire":
        return _cmd_acquire(args)
    if args.command == "release":
        return _cmd_release(args)

    return _cmd_scan(args)


if __name__ == "__main__":
    sys.exit(main())
