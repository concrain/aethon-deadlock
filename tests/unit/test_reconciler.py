"""Tests for LeaseScanner, WorkflowLeaseReconciler, and CLI."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from aethon_deadlock.__main__ import main
from aethon_deadlock.exceptions import LeaseNotHeld
from aethon_deadlock.reconciler import LeaseScanner, WorkflowLeaseReconciler


class TestLeaseScanner:
    def test_scan_returns_owner_from_value(self):
        client = MagicMock()
        client.hgetall.return_value = {b"run-abc123:my-resource": b"session:lease:{wf:plan}:my-resource"}
        client.get.return_value = b"run-abc123"
        client.ttl.return_value = 3600

        scanner = LeaseScanner(client)
        items = scanner.scan("wf:plan")

        assert len(items) == 1
        assert items[0]["owner"] == "run-abc123"
        assert items[0]["resource"] == "my-resource"
        assert items[0]["scope"] == "wf:plan"
        assert items[0]["ttl"] == 3600
        client.hgetall.assert_called_once_with("session:graph:{wf:plan}:holds")

    def test_scan_empty_scope(self):
        client = MagicMock()
        client.hgetall.return_value = {}

        scanner = LeaseScanner(client)
        items = scanner.scan("wf:plan")

        assert items == []

    def test_scan_multiple_leases(self):
        client = MagicMock()
        client.hgetall.return_value = {
            b"owner-1:res-a": b"session:lease:{wf:plan}:res-a",
            b"owner-2:res-b": b"session:lease:{wf:plan}:res-b",
        }
        client.get.side_effect = [b"owner-1", b"owner-2"]
        client.ttl.side_effect = [100, 200]

        scanner = LeaseScanner(client)
        items = scanner.scan("wf:plan")

        assert len(items) == 2
        assert items[0]["resource"] == "res-a"
        assert items[1]["resource"] == "res-b"

    def test_scan_malformed_value(self, capsys):
        client = MagicMock()
        client.hgetall.return_value = {b"x:bad-key": b"session:lease:{wf:plan}:bad-key"}
        client.get.return_value = None

        scanner = LeaseScanner(client)
        items = scanner.scan("wf:plan")

        assert items == []
        assert "skipping" in capsys.readouterr().err

    def test_scan_uses_curly_brace_pattern(self):
        client = MagicMock()
        client.hgetall.return_value = {}

        scanner = LeaseScanner(client)
        scanner.scan("wf:plan")

        client.hgetall.assert_called_once_with("session:graph:{wf:plan}:holds")


class TestWorkflowLeaseReconciler:
    def _make_reconciler(self, client=None, scanner=None, lease_mgr=None):
        client = client or MagicMock()
        scanner = scanner or MagicMock()
        lease_mgr = lease_mgr or MagicMock()
        return WorkflowLeaseReconciler(
            scanner=scanner,
            lease_manager=lease_mgr,
            client=client,
            scope="wf:plan",
            liveness_pattern="wf:plan:{owner}:_meta",
        )

    def test_is_done_owner_alive(self):
        client = MagicMock()
        client.exists.return_value = 1
        reconciler = self._make_reconciler(client=client)

        import asyncio
        result = asyncio.run(reconciler.is_done({"owner": "run-123"}))
        assert result is True
        client.exists.assert_called_once_with("wf:plan:run-123:_meta")

    def test_is_done_owner_dead(self):
        client = MagicMock()
        client.exists.return_value = 0
        reconciler = self._make_reconciler(client=client)

        import asyncio
        result = asyncio.run(reconciler.is_done({"owner": "run-dead"}))
        assert result is False

    def test_take_action_releases_lease(self):
        lease_mgr = MagicMock()
        reconciler = self._make_reconciler(lease_mgr=lease_mgr)

        import asyncio
        asyncio.run(reconciler.take_action({"resource": "my-res", "owner": "run-x"}))
        lease_mgr.release.assert_called_once_with("my-res", "run-x")

    def test_take_action_lease_not_held(self, capsys):
        lease_mgr = MagicMock()
        lease_mgr.release.side_effect = LeaseNotHeld("not held")
        reconciler = self._make_reconciler(lease_mgr=lease_mgr)

        import asyncio
        asyncio.run(reconciler.take_action({"resource": "res", "owner": "run-y"}))
        assert "already released" in capsys.readouterr().err

    def test_full_cycle_with_orphans(self):
        client = MagicMock()
        client.exists.side_effect = [1, 0]  # first alive, second dead

        scanner = MagicMock()
        scanner.scan.return_value = [
            {"owner": "alive-run", "resource": "res-a", "scope": "wf:plan", "ttl": 100},
            {"owner": "dead-run", "resource": "res-b", "scope": "wf:plan", "ttl": 50},
        ]

        lease_mgr = MagicMock()
        reconciler = self._make_reconciler(client=client, scanner=scanner, lease_mgr=lease_mgr)
        result = reconciler.run_once_sync()

        assert result.items_checked == 2
        assert result.actions_taken == 1
        lease_mgr.release.assert_called_once_with("res-b", "dead-run")

    def test_full_cycle_no_orphans(self):
        client = MagicMock()
        client.exists.return_value = 1

        scanner = MagicMock()
        scanner.scan.return_value = [
            {"owner": "alive", "resource": "res", "scope": "wf:plan", "ttl": 100},
        ]

        reconciler = self._make_reconciler(client=client, scanner=scanner)
        result = reconciler.run_once_sync()

        assert result.items_checked == 1
        assert result.actions_taken == 0


class TestCLI:
    @patch.dict("os.environ", {"GITLAB_REDIS_URL": "redis://localhost:6379/0"})
    @patch("aethon_deadlock.__main__.redis.Redis.from_url")
    def test_check_mode_clean(self, mock_from_url):
        client = MagicMock()
        mock_from_url.return_value = client
        client.hgetall.return_value = {}

        result = main(["--check", "--scope", "test", "--liveness-pattern", "test:{owner}:_meta"])
        assert result == 0

    @patch.dict("os.environ", {"GITLAB_REDIS_URL": "redis://localhost:6379/0"})
    @patch("aethon_deadlock.__main__.redis.Redis.from_url")
    def test_check_mode_orphans(self, mock_from_url):
        client = MagicMock()
        mock_from_url.return_value = client
        client.hgetall.return_value = {b"dead:stale-res": b"session:lease:{test}:stale-res"}
        client.get.return_value = b"dead-owner"
        client.ttl.return_value = 100
        client.exists.return_value = 0

        result = main(["--check", "--scope", "test", "--liveness-pattern", "test:{owner}:_meta"])
        assert result == 2

    @patch.dict("os.environ", {"GITLAB_REDIS_URL": "redis://localhost:6379/0"})
    @patch("aethon_deadlock.__main__.redis.Redis.from_url")
    def test_normal_mode_success(self, mock_from_url):
        client = MagicMock()
        mock_from_url.return_value = client
        client.hgetall.return_value = {}
        client.script_load.return_value = "sha-fake"

        result = main(["--scope", "test", "--liveness-pattern", "test:{owner}:_meta"])
        assert result == 0

    @patch.dict("os.environ", {}, clear=True)
    def test_redis_unreachable(self):
        with pytest.raises(KeyError, match="GITLAB_REDIS_URL"):
            main(["--check", "--scope", "test", "--liveness-pattern", "none"])
