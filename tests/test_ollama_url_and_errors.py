import http.client
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from unittest import mock

import backend.db as db_mod
import backend.git_ops as git_ops_mod
import backend.llm_service as llm_mod
import backend.ollama_agent as oa_mod
import backend.sandbox as sb_mod
import backend.server as srv_mod


class _FakeOllamaHandler(BaseHTTPRequestHandler):
    mode = "ok"
    requests: ClassVar[list] = []

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw_body)
        except Exception:
            payload = {}
        _FakeOllamaHandler.requests.append({"path": self.path, "payload": payload})

        if _FakeOllamaHandler.mode == "404_model":
            body = json.dumps({"error": "model 'qwen3:4b' not found"}).encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if _FakeOllamaHandler.mode == "404_path":
            body = b"404 page not found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        plan = {
            "decision": "ready",
            "title": "Увеличить контраст кнопки записи",
            "page": "index.html",
            "files": ["styles.css"],
            "change": "Сделать кнопку записи ярко-синей с белым текстом.",
            "expected_result": "Кнопка записи хорошо выделяется на главной странице.",
            "checks": ["Кнопка записи видна на главной странице"],
            "questions": [],
            "reason": "",
            "content_status": "not_applicable",
        }
        resp = {
            "message": {
                "role": "assistant",
                "content": json.dumps(plan, ensure_ascii=False),
            }
        }
        body = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class OllamaUrlAndErrorMappingTest(unittest.TestCase):
    def test_01_endpoint_normalizes_all_accepted_local_urls(self):
        cases = [
            ("http://127.0.0.1:11434", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/v1", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/v1/", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/V1/", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/api", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/api/", "http://127.0.0.1:11434/api/chat"),
            ("http://127.0.0.1:11434/api/chat", "http://127.0.0.1:11434/api/chat"),
            (
                "http://127.0.0.1:11434/v1/chat/completions",
                "http://127.0.0.1:11434/api/chat",
            ),
            ("  HTTP://LOCALHOST:11434/api/chat/  ", "http://localhost:11434/api/chat"),
        ]
        for raw, expected in cases:
            self.assertEqual(oa_mod.endpoint(raw), expected, f"Failed for {raw!r}")
            self.assertEqual(
                oa_mod.tags_endpoint(raw), expected.replace("/api/chat", "/api/tags")
            )

    def test_02_endpoint_rejects_bad_or_external_urls(self):
        bad = [
            "",
            "   ",
            None,
            "http://127.0.0.1:5432/evil",
            "http://127.0.0.1:11434/v1/v1/chat/completions",
            "https://127.0.0.1:11434/v1",
            "https://gigachat.devices.sberbank.ru/api/v1",
            "http://169.254.169.254/latest/meta-data",
            "http://user:pass@127.0.0.1:11434/v1",
            "http://127.0.0.1:11434/v1?x=1",
            "http://127.0.0.1:11434/v1#frag",
            "http://127.0.0.1:notaport/v1",
        ]
        for raw in bad:
            self.assertIsNone(oa_mod.endpoint(raw), f"Should reject {raw!r}")

    def test_03_model_normalization(self):
        self.assertEqual(oa_mod.normalize_model(""), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model(None), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("   "), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("  Qwen3:4B  "), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("QWEN3:4b"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("GigaChat-2"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("openai/gpt-4o"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("openrouter/qwen/qwen3"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("gemini-2.0-flash"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("gpt-4o-mini"), "qwen3:4b")
        self.assertEqual(oa_mod.normalize_model("  Llama3.2:3B "), "llama3.2:3b")
        self.assertEqual(llm_mod._normalize_ollama_model("Qwen3:4B"), "qwen3:4b")

    def test_04_http_error_mapping_distinguishes_missing_model_vs_bad_path(self):
        def make_err(code, body_bytes):
            return urllib.error.HTTPError(
                "http://127.0.0.1:11434/api/chat",
                code,
                "Error",
                hdrs={},
                fp=io.BytesIO(body_bytes),
            )

        class _FailOpener:
            def __init__(self, err):
                self._err = err
                self.seen_req = None

            def open(self, req, timeout=None):
                self.seen_req = req
                raise self._err

        # 1) 404 model not found
        opener_model = _FailOpener(
            make_err(404, b'{"error":"model \'qwen3:4b\' not found"}')
        )
        with mock.patch("urllib.request.build_opener", return_value=opener_model):
            with self.assertRaises(oa_mod.AgentError) as ctx:
                oa_mod.chat(
                    {
                        "LLM_BASE_URL": "http://127.0.0.1:11434/api",
                        "LLM_MODEL": " Qwen3:4B ",
                    },
                    {"type": "object"},
                    "sys",
                    {"x": 1},
                    predict=64,
                )
        msg = str(ctx.exception)
        self.assertIn("не найдена", msg)
        self.assertIn("ollama pull qwen3:4b", msg)
        self.assertIn("model 'qwen3:4b' not found", msg)
        self.assertEqual(
            opener_model.seen_req.full_url, "http://127.0.0.1:11434/api/chat"
        )
        sent_body = json.loads(opener_model.seen_req.data.decode("utf-8"))
        self.assertEqual(sent_body["model"], "qwen3:4b")

        # 2) 404 wrong URL path
        opener_path = _FailOpener(make_err(404, b"404 page not found"))
        with mock.patch("urllib.request.build_opener", return_value=opener_path):
            with self.assertRaises(oa_mod.AgentError) as ctx2:
                llm_mod._call_openai_compat(
                    "sys",
                    "usr",
                    "",
                    "http://127.0.0.1:11434/v1/chat/completions",
                    "Qwen3:4B",
                )
        msg2 = str(ctx2.exception)
        self.assertIn("Неверный адрес Ollama", msg2)
        self.assertIn("404 page not found", msg2)
        self.assertNotIn("ollama pull", msg2)
        self.assertEqual(
            opener_path.seen_req.full_url, "http://127.0.0.1:11434/api/chat"
        )

        # 3) 500 server error with JSON detail
        opener_500 = _FailOpener(make_err(500, b'{"error":"runner crashed"}'))
        with mock.patch("urllib.request.build_opener", return_value=opener_500):
            with self.assertRaises(oa_mod.AgentError) as ctx3:
                oa_mod.chat(
                    {
                        "LLM_BASE_URL": "http://127.0.0.1:11434/v1",
                        "LLM_MODEL": "qwen3:4b",
                    },
                    {"type": "object"},
                    "sys",
                    {"x": 1},
                    predict=64,
                )
        msg3 = str(ctx3.exception)
        self.assertIn("500", msg3)
        self.assertIn("runner crashed", msg3)

    def test_05_frontend_with_busy_does_not_rethrow(self):
        app_js = (
            Path(__file__).resolve().parent.parent / "frontend" / "app.js"
        ).read_text(encoding="utf-8")
        start = app_js.index("async function withBusy(")
        end = app_js.index("async function loadServerState(", start)
        block = app_js[start:end]
        self.assertIn("toast(", block)
        self.assertIn("return null;", block)
        self.assertNotIn("throw err;", block)


class TaskAnswerEndToEndOllamaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = db_mod.DB_PATH
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ.pop("DATABASE_URL", None)
        db_mod.DB_PATH = Path(cls._tmp.name) / "test_ollama404.sqlite3"
        db_mod.init_db()
        if not db_mod.list_sites():
            db_mod.create_site(name="Центр «Открытый город»", domain="open-city.local")
        git_ops_mod.ensure_workspace_initialized(sb_mod.PRIMARY_SITE_SLUG)

        cls._ollama = ThreadingHTTPServer(("127.0.0.1", 0), _FakeOllamaHandler)
        cls._ollama_port = cls._ollama.server_address[1]
        threading.Thread(target=cls._ollama.serve_forever, daemon=True).start()

        cls._srv = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls._port = cls._srv.server_address[1]
        threading.Thread(target=cls._srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls._srv.shutdown()
        cls._srv.server_close()
        cls._ollama.shutdown()
        cls._ollama.server_close()
        db_mod.DB_PATH = cls._old_db
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        cls._tmp.cleanup()

    def _req(self, method, path, body=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=15)
        headers = {}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        set_cookie = resp.getheader("Set-Cookie")
        conn.close()
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {"raw": raw}
        return resp.status, data, set_cookie

    def _make_task_with_question(self, email):
        st_r, _, set_cookie = self._req(
            "POST",
            "/api/register",
            {"email": email, "password": "Password123", "name": "Tester"},
        )
        self.assertEqual(st_r, 201)
        cookie = set_cookie.split(";", 1)[0]
        st_t, task, _ = self._req(
            "POST",
            "/api/tasks",
            {"source_message": "Сделайте кнопку заметнее", "site_id": 1},
            cookie=cookie,
        )
        self.assertEqual(st_t, 201)
        st_cl, cl, _ = self._req(
            "POST",
            f"/api/tasks/{task['id']}/clarify",
            {"mode": "demo"},
            cookie=cookie,
        )
        self.assertEqual(st_cl, 200)
        self.assertTrue(cl["unresolved_critical_questions"])
        return cookie, cl["id"], cl["unresolved_critical_questions"][0]

    def test_answer_endpoint_404_and_200_end_to_end(self):
        cookie, task_id, question = self._make_task_with_question(
            "e2e_ollama@test.local"
        )
        env = {
            "LLM_BASE_URL": f"  http://127.0.0.1:{self._ollama_port}/api  ",
            "LLM_MODEL": "  Qwen3:4B  ",
            "LLM_API_KEY": "",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            # 1) 404 model not found -> 422 with clear Russian reason
            _FakeOllamaHandler.mode = "404_model"
            _FakeOllamaHandler.requests.clear()
            st1, body1, _ = self._req(
                "POST",
                f"/api/tasks/{task_id}/answer",
                {
                    "mode": "api",
                    "answers": [
                        {"question": question, "answer": "На главной странице"}
                    ],
                },
                cookie=cookie,
            )
            self.assertEqual(st1, 422, f"Expected 422, got {st1}: {body1}")
            self.assertIn("не найдена", body1.get("error", ""))
            self.assertIn("ollama pull qwen3:4b", body1.get("error", ""))

            # 2) 404 wrong path -> 422 with "Неверный адрес Ollama"
            _FakeOllamaHandler.mode = "404_path"
            st2, body2, _ = self._req(
                "POST",
                f"/api/tasks/{task_id}/answer",
                {
                    "mode": "api",
                    "answers": [
                        {"question": question, "answer": "На главной странице"}
                    ],
                },
                cookie=cookie,
            )
            self.assertEqual(st2, 422, f"Expected 422, got {st2}: {body2}")
            self.assertIn("Неверный адрес Ollama", body2.get("error", ""))
            self.assertIn("404 page not found", body2.get("error", ""))

            # 3) 200 OK -> /api/chat called with normalized lowercase model, returns 200
            _FakeOllamaHandler.mode = "ok"
            _FakeOllamaHandler.requests.clear()
            st3, body3, _ = self._req(
                "POST",
                f"/api/tasks/{task_id}/answer",
                {
                    "mode": "api",
                    "answers": [
                        {
                            "question": question,
                            "answer": "На главной странице, синяя кнопка",
                        }
                    ],
                },
                cookie=cookie,
            )
            self.assertEqual(st3, 200, f"Expected 200, got {st3}: {body3}")
            self.assertEqual(body3.get("unresolved_critical_questions"), [])
            self.assertTrue(_FakeOllamaHandler.requests)
            self.assertEqual(_FakeOllamaHandler.requests[0]["path"], "/api/chat")
            self.assertEqual(
                _FakeOllamaHandler.requests[0]["payload"]["model"], "qwen3:4b"
            )


if __name__ == "__main__":
    unittest.main()
