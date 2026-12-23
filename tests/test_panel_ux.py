import json
import os
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ.setdefault("VOICE_PRELOAD", "0")

from backend import db, server
from backend.constructor_ai import handle_constructor_chat


class PanelUxBackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.orig_db_path = db.DB_PATH
        db.DB_PATH = Path(cls.tmp.name) / "test_panel_ux.sqlite3"
        db.init_db()
        if not db.list_sites():
            db.create_site("Школа вокала", "vocal-school.local")
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.AppHandler)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.cookie = cls._register_and_login()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        db.DB_PATH = cls.orig_db_path
        cls.tmp.cleanup()

    @classmethod
    def _req(cls, method, path, body=None, cookie=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        req = Request(cls.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                set_cookie = resp.headers.get("Set-Cookie")
                return resp.status, json.loads(raw) if raw else {}, set_cookie
        except HTTPError as e:
            raw = e.read().decode("utf-8")
            return e.code, json.loads(raw) if raw else {}, None

    @classmethod
    def _register_and_login(cls):
        st, _, sc = cls._req(
            "POST",
            "/api/register",
            {
                "name": "Тест UX",
                "email": "ux-test@example.com",
                "password": "Password123!",
            },
        )
        assert st in (200, 201), f"register failed: {st}"
        return sc.split(";")[0]

    def test_01_attach_agent_job_server_restart_reason_and_running_elapsed(self):
        st, created, _ = self._req(
            "POST",
            "/api/tasks",
            {
                "source_message": "Проверить перезапуск агента",
                "site_id": 1,
            },
            cookie=self.cookie,
        )
        self.assertEqual(st, 201)
        tid = created["id"]
        # Имитируем зависшую в БД задачу in_progress без job в памяти (после перезапуска сервера)
        db.update_task_fields(tid, {"status": "in_progress"})
        with server._AGENT_JOBS_LOCK:
            server._AGENT_JOBS.pop(tid, None)

        st2, detail, _ = self._req("GET", f"/api/tasks/{tid}", cookie=self.cookie)
        self.assertEqual(st2, 200)
        self.assertEqual(detail["status"], "confirmed")
        self.assertIn("agent_job", detail)
        self.assertEqual(detail["agent_job"]["status"], "error")
        self.assertEqual(detail["agent_job"]["reason"], "server_restart")
        self.assertIn("перезапустился", detail["agent_job"]["error"].lower())

        # Теперь имитируем реально работающую задачу in_progress с running job > 100 сек
        db.update_task_fields(tid, {"status": "in_progress"})
        server._set_agent_job(
            tid,
            status="running",
            stage="Агент готовит правку...",
            error="",
            started_at=time.time() - 135,
            finished_at=None,
        )
        st3, detail3, _ = self._req("GET", f"/api/tasks/{tid}", cookie=self.cookie)
        self.assertEqual(st3, 200)
        self.assertEqual(detail3["status"], "in_progress")
        self.assertEqual(detail3["agent_job"]["status"], "running")
        self.assertGreaterEqual(detail3["agent_job"].get("elapsed_sec", 0), 130)
        with server._AGENT_JOBS_LOCK:
            server._AGENT_JOBS.pop(tid, None)

    def test_02_suggestions_cache_and_force_refresh(self):
        with server._SUGGESTIONS_CACHE_LOCK:
            server._SUGGESTIONS_CACHE.clear()
        calls = []

        def fake_suggestions(cfg, tasks, files):
            calls.append(len(files))
            return [
                {
                    "title": "Идея " + str(len(calls)),
                    "evidence": "e1",
                    "request": "Сделай лучше",
                    "files": ["index.html"],
                }
            ]

        with (
            mock.patch.object(server, "default_agent_mode", return_value="api"),
            mock.patch.object(server, "site_suggestions", side_effect=fake_suggestions),
        ):
            st1, r1, _ = self._req(
                "POST", "/api/sites/1/suggestions", {}, cookie=self.cookie
            )
            self.assertEqual(st1, 200)
            self.assertFalse(r1["cached"])
            self.assertEqual(len(calls), 1)

            st2, r2, _ = self._req(
                "POST", "/api/sites/1/suggestions", {}, cookie=self.cookie
            )
            self.assertEqual(st2, 200)
            self.assertTrue(r2["cached"])
            self.assertEqual(len(calls), 1)
            self.assertEqual(r2["suggestions"][0]["title"], "Идея 1")

            st3, r3, _ = self._req(
                "POST", "/api/sites/1/suggestions", {"force": True}, cookie=self.cookie
            )
            self.assertEqual(st3, 200)
            self.assertFalse(r3["cached"])
            self.assertEqual(len(calls), 2)
            self.assertEqual(r3["suggestions"][0]["title"], "Идея 2")

    def test_03_constructor_chat_selected_elements_make_button(self):
        res = handle_constructor_chat(
            {
                "message": "сделай это кнопкой",
                "selected": {
                    "selector": "p.lead",
                    "tag": "p",
                    "text": "Записаться сейчас",
                },
                "selected_elements": [
                    {"selector": "p.lead", "tag": "p", "text": "Записаться сейчас"},
                ],
                "blocks_summary": [
                    {"selector": "p.lead", "tag": "p", "text": "Записаться сейчас"},
                ],
            }
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["intent"], "edit")
        self.assertEqual(len(res["operations"]), 1)
        op = res["operations"][0]
        self.assertEqual(op["op"], "update")
        self.assertEqual(op["target_selector"], "p.lead")
        self.assertIn("backgroundColor", op["style"])
        self.assertIn("borderRadius", op["style"])

    def test_04_demo_login_env_flag_off_by_default_and_on_when_enabled(self):
        with mock.patch.dict(os.environ, {"ENABLE_DEMO_LOGIN": "0"}):
            st_off, _, _ = self._req("POST", "/api/demo-login", {})
            self.assertNotEqual(st_off, 200)
        with mock.patch.dict(os.environ, {"ENABLE_DEMO_LOGIN": "1"}):
            st_on, body_on, sc_on = self._req("POST", "/api/demo-login", {})
            self.assertEqual(st_on, 200)
            self.assertIn("user", body_on)
            self.assertNotIn("role", body_on["user"])
            self.assertTrue(bool(sc_on))

    def test_05_demo_cannot_see_other_users_sites_or_reset_database(self):
        with mock.patch.dict(os.environ, {"ENABLE_DEMO_LOGIN": "1"}):
            status, demo, cookie = self._req("POST", "/api/demo-login", {})
            self.assertEqual(status, 200)
            demo_id = demo["user"]["id"]
            other = db.create_user("owner-private@example.org", "Owner", "unused")
            private_site = db.create_site(
                "Private", "private.local", owner_user_id=other["id"]
            )
            demo_site = db.create_site(
                "Demo repo", "demo-repo.local", owner_user_id=demo_id
            )
            status, state, _ = self._req("GET", "/api/state", cookie=cookie)
            self.assertEqual(status, 200)
            ids = {site["id"] for site in state["sites"]}
            self.assertIn(demo_site["id"], ids)
            self.assertNotIn(private_site["id"], ids)
            self.assertTrue(any(site["slug"] == "open-city" for site in state["sites"]))
            status, _, _ = self._req(
                "GET", f"/api/tasks?site_id={private_site['id']}", cookie=cookie
            )
            self.assertEqual(status, 404)
            status, _, _ = self._req(
                "POST", "/api/demo/reset", {"confirm": "СБРОСИТЬ"}, cookie=cookie
            )
            self.assertEqual(status, 403)
            self.assertIsNotNone(db.get_site(private_site["id"]))


if __name__ == "__main__":
    unittest.main()
