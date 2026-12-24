import base64
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import git_ops, repository, sandbox, uploads


class GitCommitsAndBranchesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.projects = self.root / "projects"
        self.projects.mkdir()

        self.patches = [
            patch.object(sandbox, "SITE_PROJECTS_DIR", self.projects),
            patch.object(git_ops, "SITE_PROJECTS_DIR", self.projects),
            patch.object(repository, "SITE_PROJECTS_DIR", self.projects),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _run_git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()

    def test_filter_branch_labels_hides_grafted_and_remote_head(self):
        labels = git_ops._filter_branch_labels(
            ["HEAD -> main", "grafted", "origin/main", "origin/HEAD", "tag: v1.0", "fork/test", "main"]
        )
        self.assertEqual(labels, ["main", "origin/main", "fork/test"])
        self.assertNotIn("grafted", labels)
        self.assertNotIn("origin/HEAD", labels)

    def test_shallow_clone_version_tree_hides_grafted(self):
        origin = self.root / "origin.git"
        self._run_git(self.root, "init", "--bare", "-b", "main", str(origin))

        seed = self.root / "seed"
        seed.mkdir()
        self._run_git(seed, "init", "-b", "main")
        self._run_git(seed, "config", "user.name", "Lead Dev")
        self._run_git(seed, "config", "user.email", "lead@example.com")
        (seed / "index.html").write_text("<h1>v1</h1>", encoding="utf-8")
        self._run_git(seed, "add", "index.html")
        self._run_git(seed, "commit", "-m", "First commit")
        (seed / "index.html").write_text("<h1>v2</h1>", encoding="utf-8")
        self._run_git(seed, "commit", "-am", "Second commit")
        self._run_git(seed, "push", str(origin), "main")

        site_dir = self.projects / "shallow-demo"
        site_dir.mkdir(parents=True)
        repo_dir = site_dir / "repository"
        self._run_git(site_dir, "clone", "--depth", "1", "--branch", "main", origin.as_uri(), str(repo_dir))
        repository.write_metadata(
            site_dir / "repository.json",
            {
                "url": "https://github.com/example/shallow-demo.git",
                "branch": "main",
                "site_path": "",
                "base_commit": self._run_git(repo_dir, "rev-parse", "HEAD"),
                "owner_user_id": 1,
            },
        )

        tree = git_ops.get_version_tree("shallow-demo")
        self.assertTrue(tree["commits"])
        for c in tree["commits"]:
            self.assertNotIn("grafted", [r.lower() for r in c["branch_labels"]])
            self.assertNotIn("grafted", [r.lower() for r in c["refs"]])
            self.assertNotIn("origin/HEAD", c["branch_labels"])
            self.assertEqual(c["author"], "Lead Dev")
        self.assertIn("main", tree["commits"][0]["branch_labels"])

    def test_format_restore_commit_message_avoids_nesting(self):
        nested = "Восстановлена версия a99a8c8 ([Откат правки #176] Изменить заголовок на главной)"
        msg = git_ops._format_restore_commit_message("b12c34d", nested)
        self.assertEqual(msg, "Восстановление версии b12c34d: Изменить заголовок на главной")
        self.assertNotIn("Восстановлена версия", msg)
        self.assertNotIn("[Откат правки", msg)

        task_msg = git_ops._format_restore_commit_message("e64c4fb", "[Task #225] Изменение цвета заголовка на розовый")
        self.assertEqual(task_msg, "Восстановление версии e64c4fb: Изменение цвета заголовка на розовый")

        empty_msg = git_ops._format_restore_commit_message("39f735d", "")
        self.assertEqual(empty_msg, "Восстановление версии 39f735d")

    def test_real_author_in_commit_rollback_restore_merge_and_fallback(self):
        slug = "author-demo"
        git_ops.create_starter_site_files(slug, "Author Demo", "demo.local")
        ws = sandbox.get_site_workspace_dir(slug)

        h_bot, _ = git_ops.commit_accepted_change(1, "Правка ботом", {"index.html": "<h1>Bot</h1>"}, site_slug=slug)
        self.assertEqual(self._run_git(ws, "log", "-1", "--pretty=format:%an|%ae", h_bot), "Notamedia AI|agent@open-city.local")

        h_user, before = git_ops.commit_accepted_change(
            2, "Правка от Вадима", {"index.html": "<h1>Vadim</h1>"}, site_slug=slug, author_name="Вадим Ооржак"
        )
        self.assertEqual(
            self._run_git(ws, "log", "-1", "--pretty=format:%an|%ae", h_user),
            "Вадим Ооржак|vadim-oorzhak@users.site4sites.local",
        )

        h_rb = git_ops.rollback_task_change(
            2, "Правка от Вадима", h_user, before, site_slug=slug, author_name="Вадим Ооржак"
        )
        self.assertEqual(self._run_git(ws, "log", "-1", "--pretty=format:%an", h_rb), "Вадим Ооржак")

        tree, meta = git_ops.restore_commit_version(slug, h_user, author_name="Вадим Ооржак")
        self.assertFalse(meta["already_current"])
        head_info = self._run_git(ws, "log", "-1", "--pretty=format:%an|%s")
        self.assertTrue(head_info.startswith(f"Вадим Ооржак|Восстановление версии {h_user}: Правка от Вадима"))

        _, fork_br = git_ops.create_fork_branch(slug, "exp-author", "HEAD")
        git_ops.commit_accepted_change(
            3, "Эксперимент", {"index.html": "<h1>Fork</h1>"}, site_slug=slug, author_name="Тестировщик"
        )
        git_ops.merge_fork_to_main(slug, fork_br, author_name="Вадим Ооржак")
        self.assertEqual(self._run_git(ws, "log", "-1", "--pretty=format:%an"), "Вадим Ооржак")

        png_bytes = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGMAAQAABQABDQottAAAAABJRU5ErkJggg==")
        up = uploads.save_site_image(slug, "logo.png", png_bytes, author_name="Вадим Ооржак")
        self.assertEqual(self._run_git(ws, "log", "-1", "--pretty=format:%an", up["commit"]), "Вадим Ооржак")

    def test_publish_fork_branch_opt_in_without_mutating_main(self):
        remote = self.root / "remote.git"
        self._run_git(self.root, "init", "--bare", "-b", "main", str(remote))
        author = self.root / "author"
        author.mkdir()
        self._run_git(author, "init", "-b", "main")
        self._run_git(author, "config", "user.name", "Author")
        self._run_git(author, "config", "user.email", "author@example.com")
        (author / "index.html").write_text("<h1>Main</h1>", encoding="utf-8")
        self._run_git(author, "add", "index.html")
        self._run_git(author, "commit", "-m", "Initial")
        self._run_git(author, "push", str(remote), "main")

        def local_transport(args, cwd, url, token="", timeout=90):
            mapped = [remote.as_uri() if arg == url else arg for arg in args]
            try:
                return self._run_git(cwd, "-c", "protocol.file.allow=always", *mapped)
            except subprocess.CalledProcessError as err:
                raise repository.RepositoryError("git failed", 502) from err

        with patch.object(repository, "git", side_effect=local_transport), patch.object(repository, "_assert_public_dns"):
            temp, info = repository.prepare_import("https://github.com/example/fork-pub", "main", "", "")
            repository.install_import("fork-pub", temp, info, 7)
            main_head_before = self._run_git(remote, "rev-parse", "refs/heads/main")

            _, fork_br = git_ops.create_fork_branch("fork-pub", "pink-header", "HEAD")
            git_ops.commit_accepted_change(
                10, "Розовый заголовок", {"index.html": "<h1>Pink</h1>"}, site_slug="fork-pub", author_name="Вадим"
            )

            with self.assertRaises(repository.RepositoryError) as err:
                repository.publish("fork-pub", "tok")
            self.assertEqual(err.exception.status, 409)

            res = repository.publish("fork-pub", "tok", publish_current_branch=True)
            self.assertFalse(res["already_published"])
            self.assertTrue(res["is_fork"])
            self.assertEqual(res["branch"], fork_br)
            self.assertEqual(self._run_git(remote, "rev-parse", f"refs/heads/{fork_br}"), res["commit"])
            self.assertEqual(self._run_git(remote, "rev-parse", "refs/heads/main"), main_head_before)
            self.assertEqual(repository.metadata("fork-pub")["base_commit"], main_head_before)

            res2 = repository.publish("fork-pub", "tok", publish_current_branch=True)
            self.assertTrue(res2["already_published"])
            self.assertEqual(res2["branch"], fork_br)


if __name__ == "__main__":
    unittest.main()
