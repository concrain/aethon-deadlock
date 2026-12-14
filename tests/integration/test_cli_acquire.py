"""Integration tests for CLI acquire subcommand."""

import os
from unittest.mock import patch

from aethon_deadlock.__main__ import main


class TestCliAcquire:
    def test_acquire_immediate(self, fake_redis_server):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            rc = main(["acquire", "test-cli", "res1", "owner1", "30"])
        assert rc == 0

    def test_acquire_blocking_immediate(self, fake_redis_server):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            rc = main(["acquire", "test-cli", "res1", "owner1", "30", "--blocking", "--timeout", "5"])
        assert rc == 0

    def test_acquire_blocking_timeout(self, fake_redis_server, redis_client):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        from aethon_deadlock.lease import LeaseManager
        mgr = LeaseManager(redis_client, "test-cli")
        mgr.acquire("res2", "holder", 300)

        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            rc = main(["acquire", "test-cli", "res2", "waiter", "30", "--blocking", "--timeout", "1", "--poll-interval", "0.2"])
        assert rc == 5

    def test_acquire_denied_no_blocking(self, fake_redis_server, redis_client):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        from aethon_deadlock.lease import LeaseManager
        mgr = LeaseManager(redis_client, "test-cli")
        mgr.acquire("res3", "holder", 300)

        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            rc = main(["acquire", "test-cli", "res3", "waiter", "30"])
        assert rc == 2

    def test_backward_compat_scan_no_subcommand(self, fake_redis_server):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            rc = main(["--check", "--scope", "test-cli", "--liveness-pattern", "none"])
        assert rc == 0


class TestCliRelease:
    def test_release_and_not_held(self, fake_redis_server):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            assert main(["acquire", "test-rel", "r1", "o1", "30"]) == 0
            assert main(["release", "test-rel", "r1", "o1"]) == 0
            assert main(["release", "test-rel", "r1", "o1"]) == 2

    def test_acquire_denied_reports_cycle(self, fake_redis_server):
        host, port = fake_redis_server.server_address
        url = f"redis://{host}:{port}/0"
        with patch.dict(os.environ, {"GITLAB_REDIS_URL": url}):
            assert main(["acquire", "test-cyc", "a", "p", "300"]) == 0
            assert main(["acquire", "test-cyc", "b", "q", "300"]) == 0
            assert main(["acquire", "test-cyc", "b", "p", "30"]) == 2
            assert main(["acquire", "test-cyc", "a", "q", "30"]) == 3
