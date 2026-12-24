"""Тесты агента-проверяющего на локальной Ollama и подтверждения файлов вне карточки задачи."""

import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import db as db_mod
from backend import git_ops, llm_service, ollama_agent
from backend import sandbox as sb_mod
from backend import server as srv_mod
from tests.test_audit_fixes import ApiClient


class _FakeHttpResponse:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def read(self, *args, **kwargs):
        return self._buf.read(*args, **kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ReviewerOllamaTest(unittest.TestCase):
    def setUp(self):
        self.task = {
            "id": 1,
            "title": "Обновить заголовок",
            "source_message": "Поменяй заголовок на главной странице",
            "change": "Изменить заголовок h1 на главной странице",
            "expected_result": "На главной странице новый заголовок",
            "acceptance_checks": ["Заголовок h1 обновлён"],
            "files": ["index.html"],
        }
        self.diff = "--- a/index.html\n+++ b/index.html\n@@ -1 +1 @@\n-<h1>Старый</h1>\n+<h1>Новый</h1>\n"
        self.ollama_cfg = {
            "LLM_BASE_URL": "http://127.0.0.1:11434",
            "LLM_API_KEY": "",
            "LLM_MODEL": "qwen3:4b",
        }

    def test_reviewer_calls_local_ollama_with_unified_num_ctx_and_schema(self):
        captured = {}

        class FakeOpener:
            def open(self, req, timeout=None):
                captured["url"] = req.full_url
                captured["timeout"] = timeout
                captured["body"] = json.loads(req.data.decode("utf-8"))
                return _FakeHttpResponse({
                    "message": {
                        "content": json.dumps({
                            "verdict": "ok",
                            "notes": [{"severity": "ok", "text": "Правка соответствует карточке задачи, лишних изменений нет."}],
                        }, ensure_ascii=False)
                    }
                })

        with mock.patch("urllib.request.build_opener", return_value=FakeOpener()):
            notes = llm_service.run_reviewer_agent(
                task=self.task,
                diff_text=self.diff,
                changed_files=["index.html"],
                out_of_scope_files=[],
                mode="api",
                api_override=self.ollama_cfg,
            )

        body = captured["body"]
        self.assertTrue(captured["url"].endswith("/api/chat"))
        self.assertFalse(body["stream"])
        self.assertFalse(body["think"])
        self.assertEqual(body["format"], llm_service.REVIEWER_SCHEMA)
        self.assertEqual(body["options"]["num_ctx"], ollama_agent.default_num_ctx())
        self.assertEqual(body["options"]["num_ctx"], 3072)
        self.assertLessEqual(body["options"]["num_predict"], 250)
        self.assertLessEqual(captured["timeout"], 45)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["severity"], "ok")
        self.assertEqual(notes[0]["mode"], "ollama")

    def test_reviewer_merges_hard_rules_with_ollama_warnings(self):
        def fake_reviewer(*args, **kwargs):
            return {
                "verdict": "warn",
                "notes": [
                    {"severity": "ok", "text": "В целом нормально."},
                    {"severity": "warn", "text": "Модель заметила изменение отступа в шапке."},
                ],
            }

        with mock.patch.object(llm_service, "_call_ollama_reviewer", side_effect=fake_reviewer):
            notes = llm_service.run_reviewer_agent(
                task=self.task,
                diff_text=self.diff,
                changed_files=["index.html", "styles.css"],
                out_of_scope_files=["styles.css"],
                mode="api",
                api_override=self.ollama_cfg,
            )

        severities = [n["severity"] for n in notes]
        modes = [n["mode"] for n in notes]
        self.assertIn("error", severities)
        self.assertIn("warn", severities)
        self.assertNotIn("ok", severities)
        self.assertIn("rules", modes)
        self.assertIn("ollama", modes)

    def test_reviewer_falls_back_to_rules_on_ollama_error(self):
        with mock.patch.object(llm_service, "_call_ollama_reviewer", side_effect=TimeoutError("timeout")):
            notes = llm_service.run_reviewer_agent(
                task=self.task,
                diff_text=self.diff,
                changed_files=["index.html"],
                out_of_scope_files=[],
                mode="api",
                api_override=self.ollama_cfg,
            )

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["severity"], "ok")
        self.assertEqual(notes[0]["mode"], "rules")
        self.assertTrue(notes[0].get("fallback"))

    def test_reviewer_demo_and_skip_llm_do_not_call_ollama(self):
        with mock.patch.object(llm_service, "_call_ollama_reviewer", side_effect=AssertionError("Ollama must not be called")):
            demo_notes = llm_service.run_reviewer_agent(
                task=self.task,
                diff_text=self.diff,
                changed_files=["index.html"],
                out_of_scope_files=[],
                mode="demo",
                api_override=self.ollama_cfg,
            )
            fast_notes = llm_service.run_reviewer_agent(
                task=self.task,
                diff_text=self.diff,
                changed_files=["index.html"],
                out_of_scope_files=[],
                mode="api",
                api_override=self.ollama_cfg,
                skip_llm=True,
            )
        self.assertEqual(demo_notes[0]["mode"], "rules")
        self.assertEqual(fast_notes[0]["mode"], "rules")


class ExtraFilesConfirmAcceptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(cls.tmp.name)
        cls.orig_db = db_mod.DB_PATH
        cls.orig_ws = sb_mod.SITE_WORKSPACE_DIR
        cls.orig_st = sb_mod.SITE_STAGING_DIR
        cls.orig_srv_st = srv_mod.SITE_STAGING_DIR
        cls.orig_demo_env = os.environ.get("ENABLE_DEMO_LOGIN")
        os.environ["ENABLE_DEMO_LOGIN"] = "1"

        db_mod.DB_PATH = tmp_path / "test_extra.db"
        sb_mod.SITE_WORKSPACE_DIR = tmp_path / "site_workspace"
        sb_mod.SITE_STAGING_DIR = tmp_path / "site_staging"
        srv_mod.SITE_STAGING_DIR = sb_mod.SITE_STAGING_DIR

        git_ops.ensure_workspace_initialized()
        db_mod.seed_preset_messages()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.client = ApiClient(cls.base_url)
        st, _ = cls.client.request(
            "POST", "/api/register",
            {"name": "Tester", "email": "reviewer@example.com", "password": "StrongPassword123!"},
        )
        assert st == 201

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        db_mod.DB_PATH = cls.orig_db
        sb_mod.SITE_WORKSPACE_DIR = cls.orig_ws
        sb_mod.SITE_STAGING_DIR = cls.orig_st
        srv_mod.SITE_STAGING_DIR = cls.orig_srv_st
        if cls.orig_demo_env is None:
            os.environ.pop("ENABLE_DEMO_LOGIN", None)
        else:
            os.environ["ENABLE_DEMO_LOGIN"] = cls.orig_demo_env
        cls.tmp.cleanup()

    def _create_confirmed_task(self, files):
        st, t = self.client.request(
            "POST",
            "/api/tasks",
            {"source_message": "Обновить текст на сайте", "site_id": 1},
        )
        self.assertEqual(st, 201)
        tid = t["id"]
        st2, _ = self.client.request(
            "PUT",
            f"/api/tasks/{tid}",
            {
                "title": "Тестовая правка",
                "page": "index.html",
                "files": files,
                "change": "Обновить текст на странице",
                "expected_result": "Текст обновлён",
                "acceptance_checks": ["Текст обновлён"],
                "human_confirmed": True,
            },
        )
        self.assertEqual(st2, 200)
        return db_mod.get_task_detail(tid)

    def test_extra_files_require_explicit_confirm_and_normal_accept_works(self):
        # 1. Правка затрагивает файл вне карточки (styles.css при карточке ["index.html"])
        task = self._create_confirmed_task(["index.html"])
        ws = sb_mod.read_workspace_files(site_slug="open-city")
        proposed = {
            "index.html": ws["index.html"] + "\n<!-- extra test 1 -->\n",
            "styles.css": ws["styles.css"] + "\n/* extra test 1 */\n",
        }
        updated = srv_mod._save_attempt_to_db(
            task, "demo", "Demo-Agent", "Тест с лишним файлом", proposed, {}
        )
        tid = updated["id"]
        att_num = updated["attempts"][-1]["number"]
        self.assertEqual(updated["attempts"][-1]["out_of_scope_files"], ["styles.css"])

        # Без confirm_extra_files -> 409 и изменения не применены
        st_409, res_409 = self.client.request(
            "POST",
            f"/api/tasks/{tid}/attempts/{att_num}/accept",
            {"comment": ""},
        )
        self.assertEqual(st_409, 409, res_409)
        self.assertTrue(res_409.get("needs_extra_files_confirm"))
        self.assertEqual(res_409.get("extra_files"), ["styles.css"])
        fresh_before = db_mod.get_task_detail(tid)
        self.assertEqual(fresh_before["status"], "review")
        self.assertNotIn("/* extra test 1 */", sb_mod.read_workspace_files(site_slug="open-city")["styles.css"])

        # С confirm_extra_files: true -> 200 и изменения применены
        st_200, res_200 = self.client.request(
            "POST",
            f"/api/tasks/{tid}/attempts/{att_num}/accept",
            {"comment": "", "confirm_extra_files": True},
        )
        self.assertEqual(st_200, 200, res_200)
        self.assertEqual(res_200["status"], "accepted")
        self.assertIn("/* extra test 1 */", sb_mod.read_workspace_files(site_slug="open-city")["styles.css"])

        # 2. Обычная правка в рамках карточки принимается сразу без confirm_extra_files
        task2 = self._create_confirmed_task(["index.html"])
        ws2 = sb_mod.read_workspace_files(site_slug="open-city")
        proposed2 = {"index.html": ws2["index.html"] + "\n<!-- in scope test -->\n"}
        updated2 = srv_mod._save_attempt_to_db(
            task2, "demo", "Demo-Agent", "Тест в рамках карточки", proposed2, {}
        )
        tid2 = updated2["id"]
        att_num2 = updated2["attempts"][-1]["number"]
        st_ok, res_ok = self.client.request(
            "POST",
            f"/api/tasks/{tid2}/attempts/{att_num2}/accept",
            {"comment": ""},
        )
        self.assertEqual(st_ok, 200, res_ok)
        self.assertEqual(res_ok["status"], "accepted")


if __name__ == "__main__":
    unittest.main()
