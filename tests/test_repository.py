import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import git_ops, repository, sandbox


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="site-repository-test-"))
        self.projects = self.root / "projects"
        self.projects.mkdir()
        self.remote = self.root / "remote.git"
        self.author = self.root / "author"
        self.run_git(self.root, "init", "--bare", str(self.remote))
        self.run_git(self.root, "init", "-b", "main", str(self.author))
        self.run_git(self.author, "config", "user.name", "Test")
        self.run_git(self.author, "config", "user.email", "test@example.invalid")
        (self.author / "web" / "css").mkdir(parents=True)
        (self.author / "web" / "index.html").write_text(
            "<html><body>First</body></html>", encoding="utf-8"
        )
        (self.author / "web" / "css" / "site.css").write_text(
            "body { color: red; }", encoding="utf-8"
        )
        self.run_git(self.author, "add", ".")
        self.run_git(self.author, "commit", "-m", "Initial")
        self.run_git(self.author, "push", str(self.remote), "main")
        self.run_git(self.remote, "symbolic-ref", "HEAD", "refs/heads/main")
        self.patches = [
            patch.object(repository, "SITE_PROJECTS_DIR", self.projects),
            patch.object(sandbox, "SITE_PROJECTS_DIR", self.projects),
            patch.object(git_ops, "SITE_PROJECTS_DIR", self.projects),
            patch.object(repository, "git", side_effect=self.local_transport),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()

        def unlock(function, name, _):
            os.chmod(name, stat.S_IWRITE)
            function(name)

        shutil.rmtree(self.root, onerror=unlock)

    @staticmethod
    def run_git(cwd, *args):
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()

    def local_transport(self, args, cwd, url, token="", timeout=90):
        mapped = [self.remote.as_uri() if arg == url else arg for arg in args]
        try:
            return self.run_git(cwd, "-c", "protocol.file.allow=always", *mapped)
        except subprocess.CalledProcessError as error:
            raise repository.RepositoryError("git failed", 502) from error

    def test_import_nested_edit_publish_and_conflict(self):
        temp, info = repository.prepare_import(
            "https://github.com/example/site", "main", "web", ""
        )
        repository.install_import("example", temp, info, 42)
        repo = self.projects / "example" / "repository"
        self.assertEqual(
            sandbox.get_site_workspace_dir("example"), (repo / "web").resolve()
        )
        self.assertIn("css/site.css", sandbox.get_site_allowed_files("example"))
        self.assertEqual(
            sandbox.validate_filename("css/site.css", "example"), "css/site.css"
        )
        with self.assertRaises(sandbox.SandboxViolation):
            sandbox.validate_filename("../secret", "example")

        (repo / "web" / "index.html").write_text(
            "<html><body>Changed</body></html>", encoding="utf-8"
        )
        self.run_git(repo, "add", "web/index.html")
        self.run_git(repo, "commit", "-m", "Edit")
        result = repository.publish("example", "private-token")
        self.assertFalse(result["already_published"])
        self.assertEqual(
            result["commit"], self.run_git(self.remote, "rev-parse", "refs/heads/main")
        )
        self.assertNotIn(
            "private-token", (self.projects / "example" / "repository.json").read_text()
        )
        self.assertNotIn("private-token", (repo / ".git" / "config").read_text())

        self.run_git(self.author, "pull", "--ff-only", str(self.remote), "main")
        (self.author / "web" / "index.html").write_text(
            "<html><body>Remote</body></html>", encoding="utf-8"
        )
        self.run_git(self.author, "commit", "-am", "Remote change")
        self.run_git(self.author, "push", str(self.remote), "main")
        synced = repository.sync("example", "")
        self.assertFalse(synced["already_current"])
        self.assertIn("Remote", (repo / "web" / "index.html").read_text())
        self.assertTrue(repository.sync("example", "")["already_current"])

        (repo / "web" / "index.html").write_text(
            "<html><body>Local</body></html>", encoding="utf-8"
        )
        self.run_git(repo, "commit", "-am", "Local change")
        (self.author / "web" / "index.html").write_text(
            "<html><body>Remote again</body></html>", encoding="utf-8"
        )
        self.run_git(self.author, "commit", "-am", "Another remote change")
        self.run_git(self.author, "push", str(self.remote), "main")
        with self.assertRaises(repository.RepositoryError) as sync_error:
            repository.sync("example", "")
        self.assertEqual(sync_error.exception.status, 409)
        with self.assertRaises(repository.RepositoryError) as error:
            repository.publish("example", "private-token")
        self.assertEqual(error.exception.status, 409)
        self.assertIn("Local", (repo / "web" / "index.html").read_text())
        self.assertIn(
            "Remote", self.run_git(self.remote, "show", "main:web/index.html")
        )

    def test_reject_unsafe_addresses(self):
        for url in (
            "http://github.com/a/b",
            "https://github.com@evil.test/a/b",
            "https://github.com/a/b?token=secret",
            "file:///tmp/site",
            "https://127.0.0.1/a/b",
            "https://localhost/a/b",
            "https://internal.local/a/b",
            "https://127.0.0.1.nip.io/a/b",
            "https://10-0-0-1.sslip.io/a/b",
            "https://site.localtest.me/a/b",
            "git@github.com:a/b.git",
        ):
            with self.assertRaises(repository.RepositoryError):
                repository.normalize_url(url)

    def test_any_public_git_host_and_browser_tree_urls(self):
        self.assertEqual(
            repository.normalize_url("https://gitlab.com/team/sub/my-site"),
            "https://gitlab.com/team/sub/my-site.git",
        )
        self.assertEqual(
            repository.normalize_url("https://codeberg.org/alice/landing/"),
            "https://codeberg.org/alice/landing.git",
        )
        url, br, path = repository.parse_repository_input(
            "https://github.com/Ket4uppp/zerno-i-par-demo/tree/main/docs", "", ""
        )
        self.assertEqual(url, "https://github.com/Ket4uppp/zerno-i-par-demo.git")
        self.assertEqual(br, "main")
        self.assertEqual(path, "docs")

    def test_windows_sslbackend_configured(self):
        with patch.object(repository.os, "name", "nt"):
            env = repository._environment(
                "https://github.com/Ket4uppp/zerno-i-par-demo.git", ""
            )
        pairs = {
            env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"]
            for i in range(int(env["GIT_CONFIG_COUNT"]))
        }
        self.assertEqual(pairs.get("http.sslbackend"), "schannel")
        self.assertEqual(pairs.get("core.quotepath"), "false")

    def test_git_error_diagnostics_have_reasons_and_hints(self):
        e_branch = repository._classify_git_error(
            "fatal: Remote branch foo not found in upstream origin",
            requested_branch="foo",
        )
        self.assertEqual(e_branch.code, "branch_not_found")
        self.assertIn("foo", e_branch.reason)
        self.assertTrue(e_branch.hint)

        e_priv = repository._classify_git_error(
            "fatal: could not read Username for 'https://github.com': terminal prompts disabled",
            token_used=False,
        )
        self.assertEqual(e_priv.code, "repo_private_or_not_found")
        self.assertTrue(e_priv.hint)

        e_ssl = repository._classify_git_error(
            "fatal: SSL certificate problem: unable to get local issuer certificate"
        )
        self.assertEqual(e_ssl.code, "ssl_error")
        self.assertTrue(e_ssl.hint)

        e_net = repository._classify_git_error(
            "fatal: unable to access 'https://github.com/a/b.git/': Could not resolve host: github.com"
        )
        self.assertEqual(e_net.code, "network_error")
        self.assertTrue(e_net.hint)

    def test_auto_detect_static_subfolder_and_build_required_diagnostics(self):
        # 1. Auto-detects single static subfolder ("web") when site_path is empty
        with tempfile.TemporaryDirectory() as d:
            repo_dir = Path(d)
            (repo_dir / "web").mkdir()
            (repo_dir / "web" / "index.html").write_text(
                "<html><body>Hi</body></html>", encoding="utf-8"
            )
            root, site_path, auto = repository._resolve_site_root(repo_dir, "")
            self.assertEqual(site_path, "web")
            self.assertTrue(auto)
            self.assertEqual(root, (repo_dir / "web").resolve())

        # 2. Detects Vite/React uncompiled template and explains how to build
        with tempfile.TemporaryDirectory() as d:
            repo_dir = Path(d)
            (repo_dir / "package.json").write_text(
                '{"devDependencies":{"vite":"^5.0.0"}}', encoding="utf-8"
            )
            (repo_dir / "index.html").write_text(
                '<html><script type="module" src="/src/main.tsx"></script></html>',
                encoding="utf-8",
            )
            with self.assertRaises(repository.RepositoryError) as ctx:
                repository._resolve_site_root(repo_dir, "")
            self.assertEqual(ctx.exception.code, "build_required")
            self.assertIn("npm run build", ctx.exception.hint)

        # 3. Multiple candidate folders return clickable detected_paths
        with tempfile.TemporaryDirectory() as d:
            repo_dir = Path(d)
            for sub in ("alpha", "beta"):
                (repo_dir / sub).mkdir()
                (repo_dir / sub / "index.html").write_text(
                    "<html></html>", encoding="utf-8"
                )
            with self.assertRaises(repository.RepositoryError) as ctx:
                repository._resolve_site_root(repo_dir, "")
            self.assertEqual(ctx.exception.code, "multiple_sites_found")
            self.assertEqual(ctx.exception.detected_paths, ["alpha", "beta"])

    def test_dns_ssrf_blocks_private_and_loopback_ips(self):
        import socket

        for bad_ip, family in (
            ("127.0.0.1", socket.AF_INET),
            ("10.0.0.5", socket.AF_INET),
            ("192.168.1.10", socket.AF_INET),
            ("169.254.169.254", socket.AF_INET),
            ("::1", socket.AF_INET6),
            ("::ffff:127.0.0.1", socket.AF_INET6),
        ):
            fake_info = [(family, socket.SOCK_STREAM, 6, "", (bad_ip, 443))]
            with patch.object(repository.socket, "getaddrinfo", return_value=fake_info):
                with self.assertRaises(repository.RepositoryError) as ctx:
                    repository._assert_public_dns("https://evil.example/a/b.git")
                self.assertEqual(ctx.exception.code, "forbidden_host")

        ok_info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.121.4", 443))]
        with patch.object(repository.socket, "getaddrinfo", return_value=ok_info):
            repository._assert_public_dns(
                "https://github.com/Ket4uppp/zerno-i-par-demo.git"
            )

    def test_download_size_watchdog_and_free_disk_guard(self):
        from collections import namedtuple

        DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])
        with patch.object(
            repository.shutil,
            "disk_usage",
            return_value=DiskUsage(10**9, 9 * 10**8, 50 * 1024 * 1024),
        ):
            with self.assertRaises(repository.RepositoryError) as ctx:
                repository._check_free_disk_space(self.root)
            self.assertEqual(ctx.exception.code, "insufficient_disk_space")
            self.assertEqual(ctx.exception.status, 507)

        with tempfile.TemporaryDirectory() as d:
            mon = Path(d)
            (mon / "big.bin").write_bytes(b"x" * 2048)

            class FakeProc:
                def __init__(self):
                    self.killed = False
                    self.returncode = -9
                    import io

                    self.stdout = io.BytesIO(b"")
                    self.stderr = io.BytesIO(b"")

                def poll(self):
                    return -9 if self.killed else None

                def kill(self):
                    self.killed = True

                def wait(self, timeout=None):
                    return self.returncode

            fake = FakeProc()
            with patch.object(repository.subprocess, "Popen", return_value=fake):
                with self.assertRaises(repository.RepositoryError) as ctx:
                    repository._run_git_monitored(
                        ["clone"], mon, {}, 5, mon, max_bytes=1024
                    )
            self.assertTrue(fake.killed)
            self.assertEqual(ctx.exception.code, "repo_too_large")

    def test_demo_editor_and_clarifier_work_on_repository_site(self):
        from backend import llm_service

        temp, info = repository.prepare_import(
            "https://github.com/example/site", "main", "", ""
        )
        self.assertEqual(info["site_path"], "web")
        self.assertTrue(info["auto_detected_path"])
        repository.install_import("coffee-demo", temp, info, 7)

        task = {
            "id": 99,
            "site_slug": "coffee-demo",
            "source_message": 'Исправь опечатку: замени "First" на "Coffee" на главной странице',
            "source_message_id": "",
        }
        card = llm_service.clarify_task(task, mode="demo")
        self.assertEqual(card["files"], ["index.html"])
        task.update(card)
        ws_files = sandbox.read_workspace_files(site_slug="coffee-demo")
        result = llm_service.run_editor_agent(task, ws_files, mode="demo")
        self.assertIn("index.html", result["files"])
        self.assertIn("Coffee", result["files"]["index.html"])


if __name__ == "__main__":
    unittest.main()
