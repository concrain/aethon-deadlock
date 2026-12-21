"""Integration tests for LeaseScanner + WorkflowLeaseReconciler against TcpFakeServer."""

from aethon_deadlock.lease import LeaseManager
from aethon_deadlock.reconciler import LeaseScanner, WorkflowLeaseReconciler


class TestLeaseScanner:
    def test_scan_finds_real_lease_keys(self, redis_client):
        mgr = LeaseManager(redis_client, scope="wf:plan")
        mgr.acquire("my-init", "run-abc", ttl_seconds=60)

        scanner = LeaseScanner(redis_client)
        items = scanner.scan("wf:plan")

        assert len(items) == 1
        assert items[0]["owner"] == "run-abc"
        assert items[0]["resource"] == "my-init"
        assert items[0]["ttl"] > 0

    def test_scan_empty_when_no_leases(self, redis_client):
        scanner = LeaseScanner(redis_client)
        assert scanner.scan("wf:plan") == []


class TestWorkflowLeaseReconciler:
    def test_releases_orphaned_lease(self, redis_client):
        mgr = LeaseManager(redis_client, scope="wf:plan")
        mgr.acquire("stale-init", "dead-run", ttl_seconds=60)

        scanner = LeaseScanner(redis_client)
        reconciler = WorkflowLeaseReconciler(
            scanner=scanner,
            lease_manager=mgr,
            client=redis_client,
            scope="wf:plan",
            liveness_pattern="wf:plan:{owner}:_meta",
        )
        result = reconciler.run_once_sync()

        assert result.items_checked == 1
        assert result.actions_taken == 1
        assert redis_client.get(b"session:lease:{wf:plan}:stale-init") is None

    def test_skips_live_lease(self, redis_client):
        mgr = LeaseManager(redis_client, scope="wf:plan")
        mgr.acquire("active-init", "live-run", ttl_seconds=60)

        redis_client.set("wf:plan:live-run:_meta", b'{"status":"running"}', ex=300)

        scanner = LeaseScanner(redis_client)
        reconciler = WorkflowLeaseReconciler(
            scanner=scanner,
            lease_manager=mgr,
            client=redis_client,
            scope="wf:plan",
            liveness_pattern="wf:plan:{owner}:_meta",
        )
        result = reconciler.run_once_sync()

        assert result.items_checked == 1
        assert result.actions_taken == 0
        assert redis_client.get(b"session:lease:{wf:plan}:active-init") is not None

    def test_mixed_live_and_orphaned(self, redis_client):
        mgr = LeaseManager(redis_client, scope="wf:plan")
        mgr.acquire("init-a", "live-run", ttl_seconds=60)
        mgr.acquire("init-b", "dead-run", ttl_seconds=60)

        redis_client.set("wf:plan:live-run:_meta", b'{"status":"running"}', ex=300)

        scanner = LeaseScanner(redis_client)
        reconciler = WorkflowLeaseReconciler(
            scanner=scanner,
            lease_manager=mgr,
            client=redis_client,
            scope="wf:plan",
            liveness_pattern="wf:plan:{owner}:_meta",
        )
        result = reconciler.run_once_sync()

        assert result.items_checked == 2
        assert result.actions_taken == 1
        assert redis_client.get(b"session:lease:{wf:plan}:init-a") is not None
        assert redis_client.get(b"session:lease:{wf:plan}:init-b") is None
