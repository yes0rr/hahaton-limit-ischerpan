import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import backend.db as db_mod
import backend.sandbox as sb_mod
import backend.server as srv_mod


class AgentRelaunchGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = db_mod.DB_PATH
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ.pop("DATABASE_URL", None)
        db_mod.DB_PATH = Path(cls._tmp.name) / "test_relaunch.sqlite3"
        db_mod.init_db()
        db_mod.seed_preset_messages()

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        # Пользователь создаётся напрямую в БД, чтобы не расходовать лимит регистраций с одного IP.
        import backend.auth as auth_mod
        user = db_mod.create_user("relaunch@example.com", "Тест повторного запуска", auth_mod.hash_password("Password123!"))
        raw_token, token_hash = auth_mod.generate_session_token()
        db_mod.create_session(user["id"], token_hash)
        cls.cookie = f"{auth_mod.SESSION_COOKIE_NAME}={raw_token}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        db_mod.DB_PATH = cls._old_db
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        cls._tmp.cleanup()

    @classmethod
    def _raw_req(cls, method, path, payload=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=20)
        headers = {}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        hdrs = dict(resp.getheaders())
        conn.close()
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {"_raw": raw}
        return resp.status, parsed, hdrs

    def _req(self, method, path, payload=None):
        st, data, _ = self._raw_req(method, path, payload, cookie=self.cookie)
        return st, data

    def _make_task(self, title):
        st, created = self._req("POST", "/api/tasks", {"site_id": 1, "source_message": title})
        self.assertEqual(st, 201, created)
        tid = created["id"]
        st, put = self._req("PUT", f"/api/tasks/{tid}", {
            "title": title,
            "page": "index.html",
            "files": ["index.html"],
            "change": title,
            "expected_result": "Заголовок обновлён",
            "acceptance_checks": ["Заголовок обновлён"],
            "human_confirmed": True,
            "unresolved_critical_questions": [],
        })
        self.assertEqual(st, 200, put)
        return tid

    def _wait_status(self, tid, statuses, timeout=6.0):
        deadline = time.time() + timeout
        task = None
        while time.time() < deadline:
            _, task = self._req("GET", f"/api/tasks/{tid}")
            if task.get("status") in statuses:
                return task
            time.sleep(0.05)
        return task

    def test_second_run_while_agent_works_or_queued_does_not_restart(self):
        tid = self._make_task("Повторный запуск во время работы")
        before = sb_mod.read_workspace_files(site_slug=sb_mod.PRIMARY_SITE_SLUG)
        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow_editor(**kwargs):
            calls.append(1)
            started.set()
            release.wait(timeout=8.0)
            return {
                "model_name": "mock-slow",
                "summary": "Медленная правка",
                "files": {"index.html": "<html><body><h1>Тест</h1><!-- relaunch guard --></body></html>"},
            }

        with mock.patch.object(srv_mod, "run_editor_agent", side_effect=slow_editor):
            st, run = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st, 202, run)
            self.assertTrue(started.wait(timeout=4.0))

            # Логика лида (63347b9): повторный async run-agent отвечает 202 и не стартует второй поток.
            st2, again = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st2, 202, again)
            self.assertEqual(again["status"], "in_progress")

            # Пока задача стоит в очереди к модели, повторный async-запрос тоже не стартует второй поток.
            srv_mod._set_agent_job(tid, queued=True, queue_position=2, queue_size=3, stage="В очереди, позиция 2 из 3")
            st3, queued = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st3, 202, queued)

            # Подтверждение/редактирование карточки поверх работающего агента отклоняется.
            st_put, put = self._req("PUT", f"/api/tasks/{tid}", {"human_confirmed": True})
            self.assertEqual(st_put, 409, put)

            st4, sync_again = self._req("POST", f"/api/tasks/{tid}/run-agent", {"mode": "demo"})
            self.assertEqual(st4, 409, sync_again)
            self.assertIn("Агент уже работает над этой задачей", sync_again.get("error", ""))
            st5, manual = self._req("POST", f"/api/tasks/{tid}/manual-submit", {"raw_response": "{}"})
            self.assertEqual(st5, 409, manual)

            self.assertEqual(len(calls), 1, "второй поток агента не должен стартовать")
            _, current = self._req("GET", f"/api/tasks/{tid}")
            self.assertEqual(current["status"], "in_progress")
            self.assertEqual(current["attempts"], [])

            release.set()
            done = self._wait_status(tid, {"review"})
            self.assertEqual(done["status"], "review", done)
            self.assertEqual(len(done["attempts"]), 1)
            self.assertEqual(len(calls), 1)

        after = sb_mod.read_workspace_files(site_slug=sb_mod.PRIMARY_SITE_SLUG)
        self.assertEqual(before, after)

    def test_run_allowed_again_after_stop(self):
        tid = self._make_task("Повторный запуск после остановки")
        started = threading.Event()
        release = threading.Event()

        def slow_editor(**kwargs):
            started.set()
            release.wait(timeout=8.0)
            return {
                "model_name": "mock-slow",
                "summary": "Поздний ответ",
                "files": {"index.html": "<!-- stopped -->"},
            }

        with mock.patch.object(srv_mod, "run_editor_agent", side_effect=slow_editor):
            st, run = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st, 202, run)
            self.assertTrue(started.wait(timeout=4.0))
            st_stop, stopped = self._req("POST", f"/api/tasks/{tid}/stop", {})
            self.assertEqual(st_stop, 200, stopped)
            self.assertTrue(stopped.get("stopped"))
            self.assertEqual(stopped["status"], "confirmed")
            release.set()

        deadline = time.time() + 4.0
        while tid in srv_mod._AGENT_ACTIVE_RUNS and time.time() < deadline:
            time.sleep(0.05)
        self.assertNotIn(tid, srv_mod._AGENT_ACTIVE_RUNS)

        before_rerun = sb_mod.read_workspace_files(site_slug=sb_mod.PRIMARY_SITE_SLUG)

        def fast_editor(**kwargs):
            return {
                "model_name": "mock-fast",
                "summary": "Повтор после остановки",
                "files": {"index.html": "<html><body><h1>Тест</h1><!-- rerun after stop --></body></html>"},
            }

        with mock.patch.object(srv_mod, "run_editor_agent", side_effect=fast_editor):
            st, rerun = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st, 202, rerun)
            done = self._wait_status(tid, {"review", "confirmed"})
            self.assertEqual(done["status"], "review", done)
            self.assertEqual(len(done["attempts"]), 1)


if __name__ == "__main__":
    unittest.main()
