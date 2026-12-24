import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import db, git_ops, sandbox
from scripts.reset_demo_site import reset_study_site


class ResetDemoSiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reset_demo_site_"))
        self.db_path = self.tmp / "app.db"
        self.ws_dir = self.tmp / "site_workspace"
        self.staging_dir = self.tmp / "site_staging"
        self.projects_dir = self.tmp / "site_projects"

        self.patches = [
            mock.patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False),
            mock.patch.object(db, "DB_PATH", self.db_path),
            mock.patch.object(sandbox, "SITE_WORKSPACE_DIR", self.ws_dir),
            mock.patch.object(sandbox, "SITE_STAGING_DIR", self.staging_dir),
            mock.patch.object(sandbox, "SITE_PROJECTS_DIR", self.projects_dir),
            mock.patch.object(git_ops, "SITE_WORKSPACE_DIR", self.ws_dir),
            mock.patch.object(git_ops, "SITE_STAGING_DIR", self.staging_dir),
            mock.patch.object(git_ops, "SITE_PROJECTS_DIR", self.projects_dir),
        ]
        for p in self.patches:
            p.start()
        db.seed_preset_messages()
        git_ops.ensure_workspace_initialized(sandbox.PRIMARY_SITE_SLUG)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_reset_only_study_site_preserves_other_users_and_sites(self):
        # 1. Создаём пользователя и второй сайт с задачами, черновиком и файлами
        user = db.create_user("other@example.com", "Другой Пользователь", "Password123!")
        other_site = db.create_site(
            "Мой рабочий сайт",
            "work.local",
            "Второй сайт",
            owner_user_id=user["id"],
        )
        other_slug = other_site["slug"]
        git_ops.create_starter_site_files(other_slug, other_site["name"], other_site["domain"])
        other_ws = sandbox.get_site_workspace_dir(other_slug)
        (other_ws / "index.html").write_text("<html><body>KEEP_OTHER_SITE</body></html>", encoding="utf-8", newline="\n")

        other_task = db.create_custom_task("Правка на другом сайте", site_id=other_site["id"])
        other_staging = self.staging_dir / f"task_{other_task}"
        other_staging.mkdir(parents=True, exist_ok=True)
        (other_staging / "keep.txt").write_text("keep", encoding="utf-8")
        db.save_constructor_draft(other_site["id"], user["id"], "index.html", changes=[{"op": "keep"}])

        # 2. Меняем учебный сайт: файлы, коммит, задача, черновик, архивация, staging
        study_task = db.create_custom_task("Лишняя задача на учебном сайте", site_id=1)
        study_staging = self.staging_dir / f"task_{study_task}"
        study_staging.mkdir(parents=True, exist_ok=True)
        (study_staging / "temp.txt").write_text("temp", encoding="utf-8")
        git_ops.commit_accepted_change(
            study_task,
            "Тестовая правка",
            {"index.html": "<html><body>DIRTY_STUDY_SITE</body></html>"},
            site_slug=sandbox.PRIMARY_SITE_SLUG,
        )
        db.save_constructor_draft(1, user["id"], "index.html", changes=[{"op": "dirty"}])
        # Скрытие учебного сайта теперь запрещено (archive_site бросает ValueError),
        # поэтому имитируем старую архивную запись напрямую через служебный обход защиты.
        try:
            db.archive_site(1, user_id=user["id"])
            raise AssertionError("archive_site должен запрещать скрытие учебного сайта")
        except ValueError:
            pass
        conn = db.get_conn()
        try:
            with conn:
                db._set_primary_site_removal_allowed(conn, True)
                conn.execute(
                    "INSERT INTO archived_sites (site_id, archived_by, archived_at) VALUES (?, ?, ?)",
                    (1, user["id"], db.now_str()),
                )
                db._set_primary_site_removal_allowed(conn, False)
        finally:
            conn.close()

        # 3. Запускаем узкий сброс учебного сайта
        res = reset_study_site()
        self.assertEqual(res["site_id"], 1)
        self.assertGreaterEqual(len(res["deleted_task_ids"]), 9)

        # 4. Учебный сайт восстановлен
        orig_index = (sandbox.SITE_ORIGINAL_DIR / "index.html").read_text(encoding="utf-8").replace("\r\n", "\n")
        live_index = (self.ws_dir / "index.html").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(live_index, orig_index)
        self.assertEqual(len(git_ops.get_git_log(sandbox.PRIMARY_SITE_SLUG)), 1)
        self.assertFalse(study_staging.exists())

        study_tasks = db.list_tasks(site_id=1)
        self.assertEqual(len(study_tasks), 8)
        self.assertEqual({t["source_message_id"] for t in study_tasks}, {"T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8"})
        draft_after = db.get_constructor_draft(1, user["id"], "index.html")
        self.assertTrue(draft_after is None or draft_after.get("changes") == [])
        self.assertNotIn(1, db.list_archived_site_ids())

        # 5. Другой пользователь и его сайт не затронуты
        self.assertIsNotNone(db.get_user_by_id(user["id"]))
        self.assertIsNotNone(db.get_site(other_site["id"]))
        self.assertIn("KEEP_OTHER_SITE", (other_ws / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((other_staging / "keep.txt").is_file())
        other_tasks = db.list_tasks(site_id=other_site["id"])
        self.assertEqual(len(other_tasks), 1)
        self.assertEqual(other_tasks[0]["id"], other_task)
        self.assertEqual(db.get_constructor_draft(other_site["id"], user["id"], "index.html")["changes"], [{"op": "keep"}])


if __name__ == "__main__":
    unittest.main()
