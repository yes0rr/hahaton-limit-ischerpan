"""Защита учебного эталона «Центр „Открытый город“» от переименования/смены домена в демо-режиме
и открытие учебного сайта по умолчанию после «Войти в демо»."""
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ.setdefault("VOICE_PRELOAD", "0")

ROOT_DIR = Path(__file__).resolve().parent.parent

from backend import db, git_ops, sandbox, server

FRONTEND_APP = ROOT_DIR / "frontend" / "app.js"


class DemoStudySiteProtectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="demo_study_site_"))
        cls.patches = [
            mock.patch.dict(os.environ, {"DATABASE_URL": "", "ENABLE_DEMO_LOGIN": "1"}, clear=False),
            mock.patch.object(db, "DB_PATH", cls.tmp / "app.db"),
            mock.patch.object(server, "check_register_rate_limit", return_value=True),
            mock.patch.object(sandbox, "SITE_WORKSPACE_DIR", cls.tmp / "site_workspace"),
            mock.patch.object(sandbox, "SITE_STAGING_DIR", cls.tmp / "site_staging"),
            mock.patch.object(sandbox, "SITE_PROJECTS_DIR", cls.tmp / "site_projects"),
            mock.patch.object(git_ops, "SITE_WORKSPACE_DIR", cls.tmp / "site_workspace"),
            mock.patch.object(git_ops, "SITE_STAGING_DIR", cls.tmp / "site_staging"),
            mock.patch.object(git_ops, "SITE_PROJECTS_DIR", cls.tmp / "site_projects"),
        ]
        for p in cls.patches:
            p.start()
        db.seed_preset_messages()
        git_ops.ensure_workspace_initialized(sandbox.PRIMARY_SITE_SLUG)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.AppHandler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls.patches):
            p.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def _req(cls, method, path, body=None, cookie=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        req = Request(cls.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}, resp.headers.get("Set-Cookie")
        except HTTPError as e:
            raw = e.read().decode("utf-8")
            try:
                return e.code, json.loads(raw) if raw else {}, None
            except ValueError:
                return e.code, {"raw": raw}, None

    @classmethod
    def _demo_cookie(cls):
        st, _, sc = cls._req("POST", "/api/demo-login", {})
        assert st == 200, st
        return sc.split(";")[0]

    @classmethod
    def _user_cookie(cls, email):
        st, _, sc = cls._req("POST", "/api/register", {"name": "Обычный пользователь", "email": email, "password": "Password123!"})
        assert st in (200, 201), st
        return sc.split(";")[0]

    def _primary(self):
        return next(s for s in db.list_sites() if s["slug"] == "open-city")

    def _demo_site(self, cookie):
        status, state, _ = self._req("GET", "/api/state", cookie=cookie)
        self.assertEqual(status, 200)
        return state["active_site"]

    def test_demo_copies_are_isolated(self):
        first, second = self._demo_cookie(), self._demo_cookie()
        one, two = self._demo_site(first), self._demo_site(second)
        self.assertNotEqual(one["id"], two["id"])
        self.assertEqual(one["name"], self._primary()["name"])
        self.assertEqual(self._req("GET", f"/api/tasks?site_id={one['id']}", cookie=second)[0], 404)

    def test_01_demo_cannot_rename_or_change_domain_of_study_site(self):
        cookie = self._demo_cookie()
        primary = self._demo_site(cookie)
        before = (primary["name"], primary.get("domain"))
        st, res, _ = self._req("PATCH", f"/api/sites/{primary['id']}", {"name": "игого"}, cookie=cookie)
        self.assertEqual(st, 403, res)
        self.assertIn("нельзя переименовать", res.get("error", ""))
        st, res, _ = self._req("PATCH", f"/api/sites/{primary['id']}", {"domain": "opeррррррр"}, cookie=cookie)
        self.assertEqual(st, 403, res)
        st, res, _ = self._req(
            "PATCH", f"/api/sites/{primary['id']}", {"name": "хахa", "domain": "xxx.local"}, cookie=cookie
        )
        self.assertEqual(st, 403, res)
        after = self._demo_site(cookie)
        self.assertEqual((after["name"], after.get("domain")), before)

    def test_02_demo_same_values_do_not_fail(self):
        cookie = self._demo_cookie()
        primary = self._demo_site(cookie)
        st, res, _ = self._req(
            "PATCH",
            f"/api/sites/{primary['id']}",
            {"name": primary["name"], "domain": primary.get("domain") or ""},
            cookie=cookie,
        )
        self.assertEqual(st, 200, res)

    def test_03_demo_can_still_rename_own_site(self):
        cookie = self._demo_cookie()
        st, site, _ = self._req("POST", "/api/sites", {"name": "Мой демо-сайт", "domain": "my-demo.local"}, cookie=cookie)
        self.assertEqual(st, 201, site)
        st, res, _ = self._req(
            "PATCH", f"/api/sites/{site['id']}", {"name": "Новое имя", "domain": "renamed.local"}, cookie=cookie
        )
        self.assertEqual(st, 200, res)
        self.assertEqual(res["site"]["name"], "Новое имя")
        self.assertEqual(res["site"]["domain"], "renamed.local")

    def test_04_regular_user_can_rename_study_site_and_own_site(self):
        cookie = self._user_cookie("regular-gb49@example.com")
        primary = self._primary()
        original = (primary["name"], primary.get("domain"))
        try:
            st, res, _ = self._req("PATCH", f"/api/sites/{primary['id']}", {"name": "Имя от владельца"}, cookie=cookie)
            self.assertEqual(st, 200, res)
            self.assertEqual(db.get_site(primary["id"])["name"], "Имя от владельца")
        finally:
            db.rename_site(primary["id"], original[0])
            if original[1]:
                db.update_site_domain(primary["id"], original[1])
        st, site, _ = self._req("POST", "/api/sites", {"name": "Сайт пользователя", "domain": "user.local"}, cookie=cookie)
        self.assertEqual(st, 201, site)
        st, res, _ = self._req("PATCH", f"/api/sites/{site['id']}", {"name": "Переименован"}, cookie=cookie)
        self.assertEqual(st, 200, res)
        self.assertEqual(res["site"]["name"], "Переименован")

    def test_05_demo_cannot_delete_study_site(self):
        cookie = self._demo_cookie()
        primary = self._demo_site(cookie)
        st, res, _ = self._req("DELETE", f"/api/sites/{primary['id']}", cookie=cookie)
        self.assertEqual(st, 403, res)
        self.assertIsNotNone(db.get_site(primary["id"]))

    def test_06_demo_state_defaults_to_study_site(self):
        cookie = self._demo_cookie()
        st, site, _ = self._req("POST", "/api/sites", {"name": "zerno demo like", "domain": "z.local"}, cookie=cookie)
        self.assertEqual(st, 201, site)
        st, state, _ = self._req("GET", "/api/state", cookie=cookie)
        self.assertEqual(st, 200)
        self.assertRegex(state["active_site"]["slug"], r"^open-city-[a-f0-9]{16}$")
        st, state, _ = self._req("GET", f"/api/state?site_id={site['id']}", cookie=cookie)
        self.assertEqual(state["active_site"]["id"], site["id"])

    def test_07_demo_can_still_create_tasks_on_study_site(self):
        cookie = self._demo_cookie()
        primary = self._demo_site(cookie)
        st, task, _ = self._req(
            "POST", "/api/tasks", {"site_id": primary["id"], "source_message": "Поменяйте телефон в подвале"}, cookie=cookie
        )
        self.assertEqual(st, 201, task)

    def test_08_frontend_demo_login_does_not_restore_last_site(self):
        js = FRONTEND_APP.read_text(encoding="utf-8")
        self.assertIn("await loadServerState(null, null, !isDemoSession());", js)
        self.assertIn("isPrimarySite && isDemoSession()", js)


if __name__ == "__main__":
    unittest.main()
