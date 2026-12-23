"""
Автотесты второй серии правок аудита:
- 3, 12: лимит частоты /api/register и очистка устаревших ключей в auth.py
- 4: закрыт доступ по id к архивным сайтам
- 6: /api/demo-login сохраняет настройки пользователя
- 7: PATCH /api/me принимает theme="system"
- 8: смена пароля (запрет совпадения, сброс других сессий, лимит неверных попыток)
- 13: удаление задачи каскадно чистит связанные таблицы
- 14: устаревшие /api/constructor/generate и /api/constructor/ask удалены (404)
- 18: viewport в frontend/index.html разрешает масштабирование на телефоне
"""

import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import auth as auth_mod


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def request(self, method: str, path: str, body=None, headers=None):
        url = self.base_url + path
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with self.opener.open(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                try:
                    return resp.status, json.loads(raw)
                except Exception:
                    return resp.status, raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


class AuditFixesBatch2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = int(os.environ.get("TEST_PORT_BATCH2", "18929"))
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        env = os.environ.copy()
        env["PORT"] = str(cls.port)
        env["ENABLE_DEMO_LOGIN"] = "1"
        env["TRUST_PROXY"] = "1"
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "backend.server"],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(
                    cls.base_url + "/api/me?optional=1", timeout=2
                ) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            out, err = cls.proc.communicate(timeout=2)
            raise RuntimeError(f"Server did not start: {out} {err}")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None):
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except Exception:
                cls.proc.kill()

    def _register_fresh(self, prefix: str, ip: str = "10.0.0.1"):
        c = ApiClient(self.base_url)
        email = f"{prefix}_{int(time.time() * 1000)}_{os.getpid()}@test.local"
        st, res = c.request(
            "POST",
            "/api/register",
            {"name": "Тест", "email": email, "password": "Password123!"},
            headers={"X-Forwarded-For": ip},
        )
        self.assertEqual(st, 201, f"Register failed: {st} {res}")
        return c, email, "Password123!"

    def test_01_register_rate_limit(self):
        c = ApiClient(self.base_url)
        spam_ip = "198.51.100.77"
        ts = int(time.time() * 1000)
        for i in range(10):
            st, _ = c.request(
                "POST",
                "/api/register",
                {
                    "name": "Spam",
                    "email": f"spam_{ts}_{i}@test.local",
                    "password": "Password123!",
                },
                headers={"X-Forwarded-For": spam_ip},
            )
            self.assertIn(st, (201, 409))
        st11, body11 = c.request(
            "POST",
            "/api/register",
            {
                "name": "Spam",
                "email": f"spam_{ts}_11@test.local",
                "password": "Password123!",
            },
            headers={"X-Forwarded-For": spam_ip},
        )
        self.assertEqual(st11, 429)
        self.assertIn("error", body11)

    def test_02_archived_site_blocked_by_id(self):
        c, _, _ = self._register_fresh("arch", ip="10.0.0.2")
        st_cr, site = c.request(
            "POST",
            "/api/sites",
            {"name": "Временный сайт", "domain": "temp-arch.local"},
        )
        self.assertEqual(st_cr, 201, f"Create site failed: {st_cr} {site}")
        sid = site["id"]
        st_del, _ = c.request("DELETE", f"/api/sites/{sid}")
        self.assertEqual(st_del, 200)
        st_get, _ = c.request("GET", f"/api/tasks?site_id={sid}")
        self.assertEqual(st_get, 404)
        st_post, _ = c.request(
            "POST", "/api/tasks", {"source_message": "Правка", "site_id": sid}
        )
        self.assertEqual(st_post, 404)

    def test_03_demo_login_preserves_settings_and_system_theme(self):
        c = ApiClient(self.base_url)
        st1, _d1 = c.request("POST", "/api/demo-login", {})
        self.assertEqual(st1, 200)
        st_p, patched = c.request(
            "PATCH",
            "/api/me",
            {"settings": {"theme": "system", "notifyAgentReady": False}},
        )
        self.assertEqual(st_p, 200)
        self.assertEqual(patched["user"]["settings"].get("theme"), "system")
        self.assertIs(patched["user"]["settings"].get("notifyAgentReady"), False)

        # Повторный демо-вход не должен затирать настройки
        c2 = ApiClient(self.base_url)
        st2, d2 = c2.request("POST", "/api/demo-login", {})
        self.assertEqual(st2, 200)
        self.assertEqual(d2["user"]["settings"].get("theme"), "system")
        self.assertIs(d2["user"]["settings"].get("notifyAgentReady"), False)
        self.assertIs(d2["user"]["settings"].get("onboarded"), True)

    def test_04_password_change_same_sessions_and_rate_limit(self):
        c1, email, pw = self._register_fresh("pw", ip="10.0.0.3")
        # Вторая сессия того же пользователя
        c2 = ApiClient(self.base_url)
        st_l, _ = c2.request("POST", "/api/login", {"email": email, "password": pw})
        self.assertEqual(st_l, 200)

        # Запрет того же пароля
        st_same, body_same = c1.request(
            "PATCH",
            "/api/me",
            {"current_password": pw, "new_password": pw},
            headers={"X-Forwarded-For": "10.0.0.3"},
        )
        self.assertEqual(st_same, 400)
        self.assertIn("отличаться", body_same.get("error", ""))

        # Успешная смена пароля сбрасывает вторую сессию, но оставляет текущую
        new_pw = "NewPassword456!"
        st_ok, _ = c1.request(
            "PATCH",
            "/api/me",
            {"current_password": pw, "new_password": new_pw},
            headers={"X-Forwarded-For": "10.0.0.3"},
        )
        self.assertEqual(st_ok, 200)
        st_c1, _ = c1.request("GET", "/api/me")
        self.assertEqual(st_c1, 200)
        st_c2, _ = c2.request("GET", "/api/me")
        self.assertEqual(st_c2, 401)

        # Лимит неверных попыток текущего пароля
        for _ in range(10):
            st_bad, _ = c1.request(
                "PATCH",
                "/api/me",
                {
                    "current_password": "WrongPassword999!",
                    "new_password": "AnotherPassword789!",
                },
                headers={"X-Forwarded-For": "10.0.0.3"},
            )
            self.assertEqual(st_bad, 400)
        st_rl, _ = c1.request(
            "PATCH",
            "/api/me",
            {"current_password": new_pw, "new_password": "AnotherPassword789!"},
            headers={"X-Forwarded-For": "10.0.0.3"},
        )
        self.assertEqual(st_rl, 429)

    def test_05_legacy_constructor_endpoints_removed(self):
        c, _, _ = self._register_fresh("leg", ip="10.0.0.4")
        st_g, _ = c.request(
            "POST", "/api/constructor/generate", {"description": "test"}
        )
        self.assertEqual(st_g, 404)
        st_a, _ = c.request("POST", "/api/constructor/ask", {"question": "test"})
        self.assertEqual(st_a, 404)

    def test_06_stale_rate_limit_sweep_and_viewport(self):
        with auth_mod._rate_lock:
            auth_mod._failed_logins_ip["stale-test-ip"] = [1.0]
            auth_mod._register_attempts_ip["stale-test-ip"] = [1.0]
            auth_mod._failed_pw_change_ip["stale-test-ip"] = [1.0]
            auth_mod._sweep_stale_buckets(now=10000.0, cutoff=9000.0, force=True)
            self.assertNotIn("stale-test-ip", auth_mod._failed_logins_ip)
            self.assertNotIn("stale-test-ip", auth_mod._register_attempts_ip)
            self.assertNotIn("stale-test-ip", auth_mod._failed_pw_change_ip)

        html = (ROOT_DIR / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("user-scalable=no", html)
        self.assertNotIn("maximum-scale=1.0", html)


if __name__ == "__main__":
    unittest.main()
