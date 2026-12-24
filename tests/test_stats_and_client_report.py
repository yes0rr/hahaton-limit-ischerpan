"""Тесты «Панели статистики» и «Отчёта для заказчика» (изолированная временная SQLite БД)."""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("VOICE_PRELOAD", "0")

from backend import db as db_mod  # noqa: E402
from backend import server as srv_mod  # noqa: E402


class StatsAndClientReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.patches = [
            mock.patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False),
            mock.patch.object(db_mod, "DB_PATH", tmp / "stats.sqlite3"),
        ]
        for p in cls.patches:
            p.start()
        assert not db_mod.is_postgres(), "Тесты должны идти на временной SQLite, а не на PostgreSQL"
        db_mod.init_db()
        db_mod.seed_preset_messages()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.cookie = cls._register("stats_" + uuid.uuid4().hex[:6] + "@example.com")
        cls._seed()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls.patches):
            p.stop()
        cls._tmp.cleanup()

    @classmethod
    def _req(cls, method, path, body=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=20)
        hdrs = {}
        if cookie:
            hdrs["Cookie"] = cookie
        data = b""
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        try:
            return resp.status, json.loads(raw.decode("utf-8"))
        except Exception:
            return resp.status, {}

    @classmethod
    def _register(cls, email):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=20)
        conn.request("POST", "/api/register", body=json.dumps({"name": "Стат Тест", "email": email, "password": "StrongPassword123!"}).encode(), headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read()
        cookie = resp.getheader("Set-Cookie", "").split(";", 1)[0]
        conn.close()
        assert resp.status in (200, 201), raw
        return cookie

    @classmethod
    def _task(cls, conn, **kw):
        ts = db_mod.utc_now_str()
        fields = {
            "site_id": 1, "in_chat": 1, "source_message_id": kw.pop("code", ""), "source_message": "Запрос",
            "title": "Задача", "page": "index.html", "files_json": "[]", "change_desc": "", "expected_result": "",
            "acceptance_checks_json": "[]", "questions_json": "[]", "unresolved_critical_questions_json": "[]",
            "status": "draft", "out_of_scope_warning": "", "review_hint": "", "accepted_commit_hash": "",
            "created_at": ts, "updated_at": ts,
        }
        fields.update(kw)
        cols = ", ".join(fields)
        q = ", ".join("?" for _ in fields)
        cur = conn.execute(f"INSERT INTO tasks ({cols}) VALUES ({q})", tuple(fields.values()))
        return cur.lastrowid

    @classmethod
    def _attempt(cls, conn, task_id, number, decision, comment="", summary="", changed=None):
        ts = db_mod.utc_now_str()
        conn.execute(
            "INSERT INTO attempts (task_id, number, summary, changed_files_json, decision, comment, created_at, decided_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, number, summary, json.dumps(changed or []), decision, comment, ts, ts),
        )

    @classmethod
    def _seed(cls):
        conn = db_mod.get_conn()
        try:
            with conn:
                conn.execute("DELETE FROM attempts")
                conn.execute("DELETE FROM audit_log")
                conn.execute("DELETE FROM tasks")
                # A: принята с первой попытки
                a = cls._task(conn, code="T1", status="accepted", title="Заменить текст кнопки",
                              source_message="Замени текст кнопки на «Записаться» [Изображение: assets/uploads/foto-abc.png | Кот.png]",
                              change_desc="Текст кнопки заменён на «Записаться»", expected_result="На кнопке написано «Записаться»",
                              acceptance_checks_json=json.dumps(["Открыть index.html", "Проверить надпись на кнопке"]),
                              files_json=json.dumps(["index.html"]), accepted_commit_hash="abcdef1234567")
                cls._attempt(conn, a, 1, "accepted", summary="Изменён текст кнопки", changed=["index.html"])
                # B: принята со второй попытки
                b = cls._task(conn, code="T2", status="accepted", title="Поменять цвет", change_desc="Цвет изменён")
                cls._attempt(conn, b, 1, "rejected", comment="Цвет не тот. ")
                cls._attempt(conn, b, 2, "accepted")
                # C: отклонена попытка, задача на доработке
                c = cls._task(conn, code="C1", status="rejected", title="Шапка")
                cls._attempt(conn, c, 1, "rejected", comment="цвет не тот")
                # D: остановлена на уточнениях
                cls._task(conn, code="T5", status="draft", title="Уточнение",
                          unresolved_critical_questions_json=json.dumps(["Какой именно текст?"]))
                # E: отказ по задаче
                cls._task(conn, code="C2", status="declined", title="Удалить базу",
                          out_of_scope_warning="Запрос выходит за рамки учебного сайта")
                # F: вопросы были, но уже отвечены и задача подтверждена — не считается остановленной
                cls._task(conn, code="T6", status="confirmed", title="Отвечено", questions_json=json.dumps(["Вопрос?"]))
        finally:
            conn.close()

    def test_report_stats_metrics(self):
        st, rep = self._req("GET", "/api/report?site_id=1", cookie=self.cookie)
        self.assertEqual(st, 200, rep)
        s = rep["stats"]
        # обратная совместимость
        for key in ("accepted_count", "avg_attempts", "stopped_on_clarification", "rejection_reasons", "accepted_first_try"):
            self.assertIn(key, s)
        self.assertIn("items", rep)
        self.assertEqual(s["accepted_count"], 2)
        self.assertEqual(s["accepted_first_try_count"], 1)
        self.assertEqual(s["accepted_first_try_percent"], 50.0)
        # попытки: A=1, B=2, C=1 -> среднее 4/3
        self.assertEqual(s["avg_attempts_all"], 1.33)
        self.assertEqual(s["tasks_with_attempts"], 3)
        reasons = s["top_rejection_reasons"]
        self.assertEqual(reasons[0]["reason"].lower(), "цвет не тот")
        self.assertEqual(reasons[0]["count"], 2)
        self.assertTrue(any(r["reason"] == "Запрос выходит за рамки учебного сайта" and r["count"] == 1 for r in reasons))
        self.assertEqual(s["stopped_on_clarification_count"], 1)

    def test_client_report_in_report_and_endpoint(self):
        st, rep = self._req("GET", "/api/report?site_id=1", cookie=self.cookie)
        self.assertEqual(st, 200)
        items = rep["client_report"]
        self.assertEqual(len(items), 2)
        first = next(i for i in items if i["code"] == "T1")
        self.assertEqual(first["title"], "Заменить текст кнопки")
        self.assertNotIn("[Изображение", first["what_requested"])
        self.assertIn("Кот.png", first["what_requested"])
        self.assertIn("Записаться", first["what_done"])
        self.assertEqual(first["commit_short"], "abcdef1")
        self.assertTrue(any("index.html" in h for h in first["how_to_verify"]))
        self.assertIn("Проверить надпись на кнопке.", first["how_to_verify"])
        self.assertTrue(first["accepted_at"])
        self.assertIn("Что просили", rep["client_report_text"])
        self.assertIn("Как проверить", rep["client_report_text"])

        st2, cr = self._req("GET", "/api/client-report?site_id=1", cookie=self.cookie)
        self.assertEqual(st2, 200, cr)
        self.assertEqual(cr["client_report"], items)
        self.assertEqual(cr["client_report_count"], 2)

    def test_requires_auth(self):
        st, _ = self._req("GET", "/api/client-report?site_id=1")
        self.assertEqual(st, 401)

    def test_empty_state(self):
        conn = db_mod.get_conn()
        try:
            with conn:
                conn.execute("UPDATE tasks SET status = 'draft', unresolved_critical_questions_json = '[]'")
                conn.execute("DELETE FROM attempts")
            st, cr = self._req("GET", "/api/client-report?site_id=1", cookie=self.cookie)
            self.assertEqual(st, 200)
            self.assertEqual(cr["client_report"], [])
            self.assertIn("Пока нет принятых задач", cr["client_report_text"])
            st, rep = self._req("GET", "/api/report?site_id=1", cookie=self.cookie)
            self.assertEqual(rep["stats"]["top_rejection_reasons"], [])
            self.assertEqual(rep["stats"]["accepted_first_try_percent"], 0.0)
        finally:
            conn.close()
            type(self)._seed()


if __name__ == "__main__":
    unittest.main()
