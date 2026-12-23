import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import backend.db as db_mod
import backend.git_ops as git_ops_mod
import backend.llm_service as llm_mod
import backend.sandbox as sandbox_mod
import backend.server as server_mod


class LlmDefaultsAndDemoFlagTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._orig_db = db_mod.DB_PATH
        db_mod.DB_PATH = Path(cls._tmpdir.name) / "test_llm_defaults.db"
        db_mod.init_db()
        if not db_mod.list_sites():
            db_mod.create_site(name="Центр «Открытый город»", domain="open-city.local")
        git_ops_mod.ensure_workspace_initialized(sandbox_mod.PRIMARY_SITE_SLUG)

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), server_mod.AppHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        db_mod.DB_PATH = cls._orig_db
        cls._tmpdir.cleanup()

    def _req(self, method, path, body=None, cookie=""):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        headers = {"Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        set_cookie = resp.getheader("Set-Cookie") or ""
        conn.close()
        try:
            data = json.loads(raw)
        except Exception:
            data = {"raw": raw}
        return resp.status, data, set_cookie

    def _register_and_cookie(self, email):
        st, _, sc = self._req(
            "POST",
            "/api/register",
            {"name": "Test User", "email": email, "password": "Password123!"},
        )
        self.assertEqual(st, 201)
        return sc.split(";", 1)[0]

    def test_01_load_env_config_defaults_to_local_ollama_qwen(self):
        with mock.patch.dict(
            os.environ,
            {"LLM_BASE_URL": "", "LLM_MODEL": "", "LLM_API_KEY": ""},
            clear=False,
        ):
            cfg = llm_mod.load_env_config()
            self.assertEqual(cfg["LLM_BASE_URL"], "http://127.0.0.1:11434/v1")
            self.assertEqual(cfg["LLM_MODEL"], "qwen3:4b")
            self.assertEqual(cfg["LLM_API_KEY"], "")
            self.assertEqual(llm_mod.default_agent_mode(), "api")

    def test_02_external_providers_forced_to_local_ollama(self):
        external_cases = [
            ("https://gigachat.devices.sberbank.ru/api/v1", "GigaChat", "secret-giga"),
            ("https://openrouter.ai/api/v1", "openai/gpt-4o-mini", "sk-or-123"),
            (
                "https://generativelanguage.googleapis.com/v1beta",
                "gemini-2.0-flash",
                "AIza123",
            ),
        ]
        for url, model, key in external_cases:
            with mock.patch.dict(
                os.environ,
                {"LLM_BASE_URL": url, "LLM_MODEL": model, "LLM_API_KEY": key},
                clear=False,
            ):
                cfg = llm_mod.load_env_config()
                self.assertEqual(cfg["LLM_BASE_URL"], "http://127.0.0.1:11434/v1")
                self.assertEqual(cfg["LLM_MODEL"], "qwen3:4b")
                self.assertEqual(cfg["LLM_API_KEY"], "")

        # Клиентский api_override с GigaChat тоже игнорируется
        cfg2 = llm_mod.model_config(
            {
                "base_url": "https://gigachat.devices.sberbank.ru/api/v1",
                "model": "GigaChat",
                "api_key": "fake-key",
            }
        )
        self.assertEqual(cfg2["LLM_BASE_URL"], "http://127.0.0.1:11434/v1")
        self.assertEqual(cfg2["LLM_MODEL"], "qwen3:4b")
        self.assertEqual(cfg2["LLM_API_KEY"], "")

    def test_03_clarify_returns_readable_422_when_ollama_unreachable(self):
        cookie = self._register_and_cookie("ollama_err@test.local")
        st_t, task, _ = self._req(
            "POST",
            "/api/tasks",
            {"source_message": "Сделай кнопку зелёной", "site_id": 1},
            cookie=cookie,
        )
        self.assertEqual(st_t, 201)

        with mock.patch.dict(
            os.environ,
            {"LLM_BASE_URL": "http://127.0.0.1:19998/v1", "LLM_MODEL": "qwen3:4b"},
            clear=False,
        ):
            st_c, body_c, _ = self._req(
                "POST",
                f"/api/tasks/{task['id']}/clarify",
                {
                    "mode": "api",
                    "api_config": {
                        "base_url": "https://gigachat.devices.sberbank.ru/api/v1",
                        "model": "GigaChat",
                        "api_key": "dummy",
                    },
                },
                cookie=cookie,
            )
        self.assertEqual(
            st_c, 422, f"Expected 422 instead of 500, got {st_c}: {body_c}"
        )
        err = body_c.get("error", "")
        self.assertIn("Ollama", err)
        self.assertNotIn("GigaChat", err)

    def test_04_me_exposes_demo_login_enabled_and_disabled_returns_403(self):
        with mock.patch.dict(os.environ, {"ENABLE_DEMO_LOGIN": "0"}, clear=False):
            st_me, me_data, _ = self._req("GET", "/api/me?optional=1")
            self.assertEqual(st_me, 200)
            self.assertFalse(me_data.get("demo_login_enabled"))

            st_dl, dl_data, _ = self._req("POST", "/api/demo-login", {})
            self.assertEqual(st_dl, 403)
            self.assertIn("Демо-вход отключён", dl_data.get("error", ""))

        with mock.patch.dict(os.environ, {"ENABLE_DEMO_LOGIN": "1"}, clear=False):
            st_me2, me_data2, _ = self._req("GET", "/api/me?optional=1")
            self.assertEqual(st_me2, 200)
            self.assertTrue(me_data2.get("demo_login_enabled"))

    def test_05_frontend_has_no_external_presets_and_migrates_legacy_config(self):
        app_js = (
            Path(__file__).resolve().parent.parent / "frontend" / "app.js"
        ).read_text(encoding="utf-8")
        self.assertNotIn("presetGigaChat", app_js)
        self.assertNotIn("presetOpenRouter", app_js)
        self.assertNotIn("presetGemini", app_js)
        self.assertNotIn("gigachat.devices.sberbank.ru", app_js)
        self.assertIn("migrateLegacyApiConfig", app_js)
        self.assertIn("demoLoginEnabled", app_js)


if __name__ == "__main__":
    unittest.main()
