import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import backend.db as db_mod
import backend.sandbox as sb_mod
import backend.server as srv_mod
import backend.constructor_ai as cai_mod


class _MockOllamaHandler(BaseHTTPRequestHandler):
    responses = []
    calls = 0
    available_models = ["qwen3:4b"]

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/api/tags":
            body = json.dumps({"models": [{"name": model} for model in self.available_models]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        _ = self.rfile.read(length)
        idx = _MockOllamaHandler.calls
        _MockOllamaHandler.calls += 1
        if idx < len(_MockOllamaHandler.responses):
            content = _MockOllamaHandler.responses[idx]
        else:
            content = '{"intent":"question","reply":"ok"}'
        body = json.dumps({
            "message": {"role": "assistant", "content": content},
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ConstructorChatAndStopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = db_mod.DB_PATH
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ.pop("DATABASE_URL", None)
        db_mod.DB_PATH = Path(cls._tmp.name) / "test_ctor.sqlite3"
        db_mod.init_db()
        db_mod.seed_preset_messages()

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        # Register a test user and keep cookie
        st, data, headers = cls._raw_req("POST", "/api/register", {
            "name": "Тест Конструктор",
            "email": "ctor@example.com",
            "password": "Password123!",
        })
        assert st in (200, 201), f"register failed: {st} {data}"
        set_cookie = headers.get("Set-Cookie", "")
        cls.cookie = set_cookie.split(";", 1)[0]

        cls.sample_blocks = [
            {"selector": "header.hero", "tag": "header", "text": "Открытый город", "color": "#0f172a", "bgColor": "#f1f5fb", "fontSize": "16px"},
            {"selector": "h1", "tag": "h1", "text": "Учебный центр Открытый город", "color": "#0f172a", "bgColor": "#ffffff", "fontSize": "28px"},
            {"selector": "p.lead", "tag": "p", "text": "Практические занятия по программированию для всех желающих.", "color": "#334155", "bgColor": "#ffffff", "fontSize": "16px"},
            {"selector": "section.reviews", "tag": "section", "text": "Отзывы студентов о курсах", "color": "#0f172a", "bgColor": "#ffffff", "fontSize": "15px"},
        ]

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
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=15)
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

    def _req(self, method, path, payload=None, auth=True):
        st, data, _ = self._raw_req(method, path, payload, cookie=self.cookie if auth else None)
        return st, data

    def test_01_auth_required_for_status_chat_and_stop(self):
        st1, _ = self._req("GET", "/api/constructor/status", auth=False)
        st2, _ = self._req("POST", "/api/constructor/chat", {"message": "привет"}, auth=False)
        st3, _ = self._req("POST", "/api/tasks/1/stop", {}, auth=False)
        self.assertEqual(st1, 401)
        self.assertEqual(st2, 401)
        self.assertEqual(st3, 401)

    def test_02_status_disconnected_without_model(self):
        cai_mod._AI_STATUS_CACHE.clear()
        with mock.patch.object(cai_mod, "model_config", return_value={"LLM_BASE_URL": "", "LLM_API_KEY": "", "LLM_MODEL": "qwen3:4b"}):
            st, data = self._req("GET", "/api/constructor/status?fresh=1")
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertFalse(data["connected"])
        self.assertEqual(data["mode"], "template")
        self.assertIn("не подключён", data["label"])

    def test_03_chat_template_question_edit_and_no_new_site(self):
        cai_mod._AI_STATUS_CACHE.clear()
        no_llm = {"LLM_BASE_URL": "", "LLM_API_KEY": "", "LLM_MODEL": "qwen3:4b"}
        with mock.patch.object(cai_mod, "model_config", return_value=no_llm):
            # 1) Вопрос
            st, q_res = self._req("POST", "/api/constructor/chat", {
                "site_id": 1,
                "message": "Как сделать кнопку заметнее?",
                "blocks_summary": self.sample_blocks,
            })
            self.assertEqual(st, 200)
            self.assertEqual(q_res["intent"], "question")
            self.assertTrue(q_res["used_fallback"])
            self.assertEqual(q_res["fallback_label"], cai_mod.FALLBACK_LABEL)

            # 2) Точечная правка: кнопка под заголовком
            self.assertGreaterEqual(q_res["response_ms"], 0)

            st, btn_res = self._req("POST", "/api/constructor/chat", {
                "site_id": 1,
                "message": "Сделай кнопку Записаться под заголовком",
                "blocks_summary": self.sample_blocks,
            })
            self.assertEqual(st, 200)
            self.assertEqual(btn_res["intent"], "edit")
            self.assertTrue(btn_res["used_fallback"])
            self.assertEqual(len(btn_res["operations"]), 1)
            op = btn_res["operations"][0]
            self.assertEqual(op["op"], "add")
            self.assertEqual(op["block"]["type"], "button")
            self.assertEqual(op["block"]["text"], "Записаться")
            self.assertEqual(op["position"], "after")
            self.assertEqual(op["target_selector"], "h1")

            # 3) Точечная правка: цвет шапки
            st, col_res = self._req("POST", "/api/constructor/chat", {
                "site_id": 1,
                "message": "Поменяй цвет шапки на тёмно-зелёный",
                "blocks_summary": self.sample_blocks,
            })
            self.assertEqual(st, 200)
            self.assertEqual(col_res["intent"], "edit")
            self.assertEqual(col_res["operations"][0]["op"], "update")
            self.assertEqual(col_res["operations"][0]["style"]["backgroundColor"], "#14532d")

            # 4) Точечная правка: удалить отзывы
            st, rem_res = self._req("POST", "/api/constructor/chat", {
                "site_id": 1,
                "message": "Удали отзывы",
                "blocks_summary": self.sample_blocks,
            })
            self.assertEqual(st, 200)
            self.assertEqual(rem_res["intent"], "edit")
            self.assertEqual(rem_res["operations"][0]["op"], "remove")
            self.assertEqual(rem_res["operations"][0]["target_selector"], "section.reviews")

            # 5) Запрос на создание нового сайта вежливо отклоняется
            st, new_res = self._req("POST", "/api/constructor/chat", {
                "site_id": 1,
                "message": "Собери новый сайт для кофейни",
                "blocks_summary": self.sample_blocks,
            })
            self.assertEqual(st, 200)
            self.assertEqual(new_res["intent"], "question")
            self.assertEqual(new_res["operations"], [])
            self.assertIn("не входит", new_res["reply"].lower())

    def test_04_validation_rejects_dangerous_html_js_and_selectors(self):
        bad_ops = [
            {"op": "add", "block": {"type": "button", "text": "<script>alert(1)</script>"}},
            {"op": "update", "target_selector": "h1", "attr": {"href": "javascript:alert(1)"}},
            {"op": "update", "target_selector": "h1", "style": {"backgroundColor": "url(evil.js)"}},
            {"op": "remove", "target_selector": "body"},
            {"op": "exec", "target_selector": "h1"},
            {"op": "add", "block": {"type": "iframe", "text": "x"}},
            {"op": "update", "target_selector": "h1", "text": "<img src=x onerror=alert(1)>"},
        ]
        valid, rejected = cai_mod.validate_operations(bad_ops, blocks_summary=self.sample_blocks)
        self.assertEqual(valid, [])
        self.assertEqual(rejected, len(bad_ops))

    def test_05_ollama_on_custom_port_and_chat_repair(self):
        mock_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOllamaHandler)
        mport = mock_srv.server_address[1]
        mt = threading.Thread(target=mock_srv.serve_forever, daemon=True)
        mt.start()
        try:
            cfg = {
                "LLM_BASE_URL": f"http://127.0.0.1:{mport}/v1",
                "LLM_API_KEY": "",
                "LLM_MODEL": "qwen3:4b",
            }
            cai_mod._AI_STATUS_CACHE.clear()
            with mock.patch.object(cai_mod, "model_config", return_value=cfg):
                # Статус: подключён
                st, sdata = self._req("GET", "/api/constructor/status?fresh=1")
                self.assertEqual(st, 200)
                self.assertTrue(sdata["connected"])
                self.assertEqual(sdata["model"], "qwen3:4b")
                self.assertEqual(sdata["provider"], "ollama")

                with mock.patch.object(_MockOllamaHandler, "available_models", ["qwen3:8b"]):
                    st, sdata = self._req("GET", "/api/constructor/status?fresh=1")
                    self.assertEqual(st, 200)
                    self.assertFalse(sdata["connected"])
                    self.assertIn("qwen3:4b", sdata["reason"])
                cai_mod._AI_STATUS_CACHE.clear()

                # Битый JSON на первой попытке -> успешный ремонт на второй
                _MockOllamaHandler.calls = 0
                _MockOllamaHandler.responses = [
                    "not valid json at all {{{",
                    json.dumps({
                        "intent": "edit",
                        "reply": "Добавил кнопку «Записаться».",
                        "operations": [{
                            "op": "add",
                            "position": "after",
                            "target_selector": "h1",
                            "block": {"type": "button", "text": "Записаться", "color": "#ffffff", "bg_color": "#0b67f5"},
                            "summary": "Добавлена кнопка «Записаться»",
                        }],
                    }, ensure_ascii=False),
                ]
                st, r1 = self._req("POST", "/api/constructor/chat", {
                    "site_id": 1,
                    "message": "Сделай кнопку Записаться под заголовком",
                    "blocks_summary": self.sample_blocks,
                })
                self.assertEqual(st, 200)
                self.assertFalse(r1["used_fallback"])
                self.assertEqual(r1["intent"], "edit")
                self.assertEqual(len(r1["operations"]), 1)
                self.assertEqual(_MockOllamaHandler.calls, 2)

                # Опасная операция от модели отклоняется (400)
                _MockOllamaHandler.calls = 0
                _MockOllamaHandler.responses = [
                    json.dumps({
                        "intent": "edit",
                        "reply": "Готово",
                        "operations": [{"op": "add", "block": {"type": "button", "text": "<script>alert(1)</script>"}}],
                    }, ensure_ascii=False),
                ]
                st, r2 = self._req("POST", "/api/constructor/chat", {
                    "site_id": 1,
                    "message": "Добавь скрипт",
                    "blocks_summary": self.sample_blocks,
                })
                self.assertEqual(st, 400)
                self.assertFalse(r2["ok"])
                self.assertGreater(r2["rejected_ops"], 0)

                # Если модель вернула intent=generate, сервер вежливо отказывает
                _MockOllamaHandler.calls = 0
                _MockOllamaHandler.responses = [
                    json.dumps({"intent": "generate", "reply": "Новый сайт", "blocks": []}, ensure_ascii=False),
                ]
                st, r3 = self._req("POST", "/api/constructor/chat", {
                    "site_id": 1,
                    "message": "Переделай всё с чистого листа",
                    "blocks_summary": self.sample_blocks,
                })
                self.assertEqual(st, 200)
                self.assertEqual(r3["intent"], "question")
                self.assertEqual(r3["operations"], [])
                self.assertIn("не входит", r3["reply"].lower())
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()

    def test_06_draft_persists_chat_history(self):
        hist = [
            {"role": "user", "text": "Сделай кнопку Записаться"},
            {"role": "bot", "intent": "edit", "text": "Добавил кнопку «Записаться»."},
        ]
        st, saved = self._req("PUT", "/api/constructor/draft", {
            "site_id": 1,
            "page_file": "index.html",
            "changes": [{"selector": "h1", "kind": "add", "summary": "Кнопка"}],
            "chat_history": hist,
        })
        self.assertEqual(st, 200)
        self.assertEqual(len(saved["draft"]["chat_history"]), 2)

        st2, loaded = self._req("GET", "/api/constructor/draft?site_id=1&page=index.html")
        self.assertEqual(st2, 200)
        self.assertEqual(len(loaded["draft"]["chat_history"]), 2)
        self.assertEqual(loaded["draft"]["chat_history"][0]["text"], "Сделай кнопку Записаться")

    def test_07_stop_running_agent_cleans_sandbox_and_keeps_site_untouched(self):
        # Создаём задачу и подтверждаем её
        st, created = self._req("POST", "/api/tasks", {
            "site_id": 1,
            "source_message": "Поменяй текст заголовка на Тест остановки",
        })
        self.assertIn(st, (200, 201))
        tid = created["id"]
        st_put, put_data = self._req("PUT", f"/api/tasks/{tid}", {"title": "Тест остановки", "page": "index.html", "files": ["index.html"], "change": "Поменять заголовок", "expected_result": "Новый заголовок", "acceptance_checks": ["Заголовок обновлён"], "human_confirmed": True, "unresolved_critical_questions": []})
        self.assertEqual(st_put, 200, f"PUT failed: {put_data}")

        before_files = sb_mod.read_workspace_files(site_slug=sb_mod.PRIMARY_SITE_SLUG)

        started_ev = threading.Event()
        release_ev = threading.Event()

        def slow_editor(**kwargs):
            started_ev.set()
            release_ev.wait(timeout=5.0)
            return {
                "model_name": "mock-slow",
                "summary": "Поздний ответ после остановки",
                "files": {"index.html": before_files["index.html"] + "\n<!-- should not apply -->"},
            }

        with mock.patch.object(srv_mod, "run_editor_agent", side_effect=slow_editor):
            st_run, run_data = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st_run, 202)
            self.assertEqual(run_data["status"], "in_progress")
            self.assertTrue(started_ev.wait(timeout=3.0))

            # Останавливаем агента
            st_stop, stop_data = self._req("POST", f"/api/tasks/{tid}/stop", {})
            self.assertEqual(st_stop, 200)
            self.assertTrue(stop_data.get("stopped"))
            self.assertEqual(stop_data["status"], "confirmed")
            self.assertEqual(stop_data["agent_job"]["status"], "stopped")
            st_again, _ = self._req("POST", f"/api/tasks/{tid}/run-agent", {"async": True, "mode": "demo"})
            self.assertEqual(st_again, 409)

            # Отпускаем фоновый поток и убеждаемся, что он не перезаписал статус и не создал попытку
            release_ev.set()
            time.sleep(0.3)

        st_get, final_task = self._req("GET", f"/api/tasks/{tid}")
        self.assertEqual(st_get, 200)
        self.assertEqual(final_task["status"], "confirmed")
        self.assertEqual(len(final_task["attempts"]), 0)
        audit_types = [a["event_type"] for a in final_task.get("audit_log", [])]
        self.assertIn("agent_stopped", audit_types)

        # Песочница очищена, сайт не изменён
        staging_att = sb_mod.SITE_STAGING_DIR / f"task_{tid}" / "attempt_1"
        self.assertFalse(staging_att.exists())
        after_files = sb_mod.read_workspace_files(site_slug=sb_mod.PRIMARY_SITE_SLUG)
        self.assertEqual(before_files, after_files)


    def test_failed_retry_keeps_rejection_and_allows_next_run(self):
        st, created = self._req("POST", "/api/tasks", {"site_id": 1, "source_message": "Обнови заголовок"})
        self.assertEqual(st, 201)
        route = f"/api/tasks/{created['id']}"
        st, _ = self._req("PUT", route, {
            "title": "Обновить заголовок", "page": "index.html", "files": ["index.html"], "change": "Обновить заголовок",
            "expected_result": "Новый заголовок", "acceptance_checks": ["Заголовок изменён"],
            "human_confirmed": True,
        })
        self.assertEqual(st, 200)
        before = sb_mod.read_workspace_files()["index.html"]
        result = {
            "model_name": "Правила (тест)",
            "summary": "Проверка повтора",
            "files": {"index.html": before + "\\n<!-- retry fixture -->"},
        }
        stages = []

        def editor(**kwargs):
            stages.append(kwargs["rejection_comment"])
            if len(stages) == 2:
                raise srv_mod.AgentError("Тестовая ошибка Ollama")
            return result

        with mock.patch.object(srv_mod, "run_editor_agent", side_effect=editor):
            st, task = self._req("POST", route + "/run-agent", {"mode": "api"})
            self.assertEqual(st, 200, task)
            st, stored = self._req("GET", route)
            self.assertEqual(st, 200)
            ready = next(event for event in stored["audit_log"] if event["event_type"] == "attempt_ready")
            self.assertEqual(ready["details"]["attempt"], 1)
            self.assertGreaterEqual(ready["details"]["response_ms"], 0)
            reject_route = route + "/attempts/1/reject"
            st, _ = self._req("POST", reject_route, {"comment": "Сохрани оба блока", "rerun": True})
            self.assertEqual(st, 422)
            st, task = self._req("POST", reject_route, {"comment": "Дубликат", "rerun": True})
            self.assertEqual(st, 200, task)
            self.assertEqual(task["status"], "rejected")
            self.assertEqual(task["attempts"][0]["comment"], "Сохрани оба блока")
            self.assertEqual(task["agent_job"]["status"], "error")
            self.assertEqual(len([a for a in task["audit_log"] if a["event_type"] == "attempt_rejected"]), 1)
            st, task = self._req("POST", route + "/run-agent", {"mode": "api"})
            self.assertEqual(st, 200, task)
            self.assertEqual(task["status"], "review")
            self.assertEqual([a["decision"] for a in task["attempts"]], ["rejected", "pending"])
            self.assertEqual(stages, ["", "Сохрани оба блока", "Сохрани оба блока"])

        latest_staging = sb_mod.SITE_STAGING_DIR / f"task_{created['id']}" / "attempt_2" / "index.html"
        self.assertTrue(latest_staging.is_file())
        st, current = self._req("POST", route + "/stop", {})
        self.assertEqual(st, 200)
        self.assertFalse(current["stopped"])
        self.assertEqual(current["status"], "review")
        self.assertTrue(latest_staging.is_file())


if __name__ == "__main__":
    unittest.main()
