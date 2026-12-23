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
        (self.author / "web" / "index.html").write_text("<html><body>First</body></html>", encoding="utf-8")
        (self.author / "web" / "css" / "site.css").write_text("body { color: red; }", encoding="utf-8")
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
        return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()

    def local_transport(self, args, cwd, url, token="", timeout=90):
        mapped = [self.remote.as_uri() if arg == url else arg for arg in args]
        try:
            return self.run_git(cwd, "-c", "protocol.file.allow=always", *mapped)
        except subprocess.CalledProcessError as error:
            raise repository.RepositoryError("git failed", 502) from error

    def test_import_nested_edit_publish_and_conflict(self):
        temp, info = repository.prepare_import("https://github.com/example/site", "main", "web", "")
        repository.install_import("example", temp, info, 42)
        repo = self.projects / "example" / "repository"
        self.assertEqual(sandbox.get_site_workspace_dir("example"), (repo / "web").resolve())
        self.assertIn("css/site.css", sandbox.get_site_allowed_files("example"))
        self.assertEqual(sandbox.validate_filename("css/site.css", "example"), "css/site.css")
        with self.assertRaises(sandbox.SandboxViolation):
            sandbox.validate_filename("../secret", "example")

        (repo / "web" / "index.html").write_text("<html><body>Changed</body></html>", encoding="utf-8")
        self.run_git(repo, "add", "web/index.html")
        self.run_git(repo, "commit", "-m", "Edit")
        result = repository.publish("example", "private-token")
        self.assertFalse(result["already_published"])
        self.assertEqual(result["commit"], self.run_git(self.remote, "rev-parse", "refs/heads/main"))
        self.assertNotIn("private-token", (self.projects / "example" / "repository.json").read_text())
        self.assertNotIn("private-token", (repo / ".git" / "config").read_text())

        self.run_git(self.author, "pull", "--ff-only", str(self.remote), "main")
        (self.author / "web" / "index.html").write_text("<html><body>Remote</body></html>", encoding="utf-8")
        self.run_git(self.author, "commit", "-am", "Remote change")
        self.run_git(self.author, "push", str(self.remote), "main")
        synced = repository.sync("example", "")
        self.assertFalse(synced["already_current"])
        self.assertIn("Remote", (repo / "web" / "index.html").read_text())
        self.assertTrue(repository.sync("example", "")["already_current"])

        (repo / "web" / "index.html").write_text("<html><body>Local</body></html>", encoding="utf-8")
        self.run_git(repo, "commit", "-am", "Local change")
        (self.author / "web" / "index.html").write_text("<html><body>Remote again</body></html>", encoding="utf-8")
        self.run_git(self.author, "commit", "-am", "Another remote change")
        self.run_git(self.author, "push", str(self.remote), "main")
        with self.assertRaises(repository.RepositoryError) as sync_error:
            repository.sync("example", "")
        self.assertEqual(sync_error.exception.status, 409)
        with self.assertRaises(repository.RepositoryError) as error:
            repository.publish("example", "private-token")
        self.assertEqual(error.exception.status, 409)
        self.assertIn("Local", (repo / "web" / "index.html").read_text())
        self.assertIn("Remote", self.run_git(self.remote, "show", "main:web/index.html"))

    def test_reject_unsafe_addresses(self):
        for url in ("http://github.com/a/b", "https://github.com@evil.test/a/b",
                    "https://github.com/a/b?token=secret", "file:///tmp/site"):
            with self.assertRaises(repository.RepositoryError):
                repository.normalize_url(url)


if __name__ == "__main__":
    unittest.main()
