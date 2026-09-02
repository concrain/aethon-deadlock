"""CLI entry point: python -m aethon_deadlock [--check] [--scope wf:plan]."""

from __future__ import annotations

import argparse
import os
import sys

import redis

from .lease import LeaseManager
from .reconciler import LeaseScanner, WorkflowLeaseReconciler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan and release orphaned workflow leases")
    parser.add_argument("--check", action="store_true", help="Report orphans without releasing")
    parser.add_argument("--scope", default="wf:plan", help="Lease scope to scan (default: wf:plan)")
    parser.add_argument(
        "--liveness-pattern",
        default="wf:plan:{owner}:_meta",
        help="Redis key pattern for liveness check",
    )
    args = parser.parse_args(argv)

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


if __name__ == "__main__":
    sys.exit(main())
