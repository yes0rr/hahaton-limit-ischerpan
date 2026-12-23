import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend import db
from backend.server import AppHandler


class CardValidationAndJournalSnapshotTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = db.DB_PATH
        self._old_demo = os.environ.get("ENABLE_DEMO_LOGIN")
        db.DB_PATH = Path(self._tmp.name) / "test_app.db"
        os.environ["ENABLE_DEMO_LOGIN"] = "1"
        db.init_db()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AppHandler)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar())
        )
        st, _ = self._req("POST", "/api/demo-login", {})
        self.assertEqual(st, 200)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        db.DB_PATH = self._old_db
        if self._old_demo is None:
            os.environ.pop("ENABLE_DEMO_LOGIN", None)
        else:
            os.environ["ENABLE_DEMO_LOGIN"] = self._old_demo
        self._tmp.cleanup()

    def _req(self, method, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(body)
            except Exception:
                return e.code, {"raw": body}

    def test_empty_acceptance_criteria_rejected_and_snapshot_saved(self):
        st, created = self._req(
            "POST",
            "/api/tasks",
            {"source_message": "Сделай кнопку зелёной", "site_id": 1},
        )
        self.assertEqual(st, 201)
        tid = created["id"]

        # Empty acceptance criteria must be rejected with 400
        st_bad, bad = self._req(
            "PUT",
            f"/api/tasks/{tid}",
            {
                "title": "Зелёная кнопка",
                "page": "index.html",
                "change": "Покрасить кнопку",
                "expected_result": "Кнопка зелёная",
                "acceptance_checks": ["   ", ""],
                "unresolved_critical_questions": [],
                "human_confirmed": False,
            },
        )
        self.assertEqual(st_bad, 400)
        self.assertIn("критерий", bad.get("error", "").lower())

        # Valid save stores card_snapshot in audit_log
        st_ok, updated = self._req(
            "PUT",
            f"/api/tasks/{tid}",
            {
                "title": "Зелёная кнопка",
                "page": "index.html",
                "change": "Покрасить главную кнопку в зелёный",
                "expected_result": "Кнопка зелёная и кликабельная",
                "acceptance_checks": [
                    "Кнопка имеет зелёный фон",
                    "Кнопка открывает форму",
                ],
                "unresolved_critical_questions": ["Какой оттенок зелёного?"],
                "human_confirmed": False,
            },
        )
        self.assertEqual(st_ok, 200)
        logs = updated.get("audit_log") or []
        card_entries = [x for x in logs if x.get("event_type") == "card_updated"]
        self.assertTrue(card_entries, "Expected card_updated entry in audit_log")
        snap = (card_entries[0].get("details") or {}).get("card_snapshot")
        self.assertIsInstance(snap, dict)
        self.assertEqual(snap["title"], "Зелёная кнопка")
        self.assertEqual(snap["page"], "index.html")
        self.assertEqual(len(snap["acceptance_checks"]), 2)
        self.assertEqual(snap["open_questions"], ["Какой оттенок зелёного?"])

        # Confirming also records snapshot
        st_conf, confirmed = self._req(
            "PUT",
            f"/api/tasks/{tid}",
            {
                "title": "Зелёная кнопка (финал)",
                "page": "index.html",
                "change": "Покрасить главную кнопку в зелёный",
                "expected_result": "Кнопка зелёная и кликабельная",
                "acceptance_checks": ["Кнопка имеет зелёный фон"],
                "unresolved_critical_questions": [],
                "human_confirmed": True,
            },
        )
        self.assertEqual(st_conf, 200)
        conf_entries = [
            x
            for x in (confirmed.get("audit_log") or [])
            if x.get("event_type") == "task_confirmed"
        ]
        self.assertTrue(conf_entries)
        snap2 = (conf_entries[0].get("details") or {}).get("card_snapshot")
        self.assertEqual(snap2["title"], "Зелёная кнопка (финал)")
        self.assertEqual(snap2["open_questions"], [])


if __name__ == "__main__":
    unittest.main()
