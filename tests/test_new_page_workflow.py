import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import ExitStack
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from backend import db, git_ops, ollama_agent, sandbox, server


class NewPageWorkflowTest(unittest.TestCase):
    def test_create_preview_accept_and_rollback(self):
        with ExitStack() as stack:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            workspace, staging = root / "site_workspace", root / "site_staging"
            stack.enter_context(patch.dict(os.environ, {"DATABASE_URL": "", "ENABLE_DEMO_LOGIN": "1"}))
            stack.enter_context(patch.object(db, "DB_PATH", root / "app.db"))
            stack.enter_context(patch.object(sandbox, "SITE_WORKSPACE_DIR", workspace))
            stack.enter_context(patch.object(sandbox, "SITE_STAGING_DIR", staging))
            stack.enter_context(patch.object(server, "SITE_STAGING_DIR", staging))
            stack.enter_context(patch.object(sandbox, "SITE_ORIGINAL_DIR", root / "site_original"))
            completion = stack.enter_context(patch.object(ollama_agent, "chat", return_value={"heading": "Часы работы"}))
            workspace.mkdir()
            homepage = '<html><body><a class="button" href="#menu"><span>Посмотреть меню</span> ↗</a></body></html>'
            (workspace / "index.html").write_text(homepage, encoding="utf-8")
            git_ops.ensure_workspace_initialized()
            db.seed_preset_messages()
            httpd = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), server.AppHandler))
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            stack.callback(httpd.shutdown)
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(CookieJar())
            )
            base = f"http://127.0.0.1:{httpd.server_port}"

            def request(method, path, body=None, status=200):
                data = None if body is None else json.dumps(body).encode()
                req = urllib.request.Request(base + path, data, method=method, headers={"Content-Type": "application/json"})
                try:
                    response = opener.open(req, timeout=15)
                except urllib.error.HTTPError as error:
                    response = error
                with response:
                    content = response.read().decode("utf-8")
                    self.assertEqual(response.status, status, content)
                    return json.loads(content) if response.headers.get_content_type() == "application/json" else content

            request("POST", "/api/register", {"name": "Tester", "email": "new-page@example.com", "password": "StrongPassword123!"}, status=201)
            message = (
                "Создай страницу info/hours.html с заголовком «Часы работы» и 100 маленьких кнопок: "
                "10 в ширину и 10 в высоту, кнопки пустые и ничего не делают. "
                "На главной странице под кнопкой «Посмотреть меню» сделай такую же кнопку с текстом «Часы работы»."
            )
            task = request("POST", "/api/tasks", {"source_message": message, "site_id": 1}, status=201)
            api_task = f"/api/tasks/{task['id']}"
            task = request("POST", f"{api_task}/clarify", {"mode": "api"})
            self.assertEqual(task["unresolved_critical_questions"], [])
            self.assertEqual(task["files"], ["info/hours.html", "index.html"])
            request("PUT", api_task, {"files": task["files"], "human_confirmed": True})
            task = request("POST", f"{api_task}/run-agent", {"mode": "api"})
            completion.assert_called_once()
            attempt = task["attempts"][0]
            self.assertEqual(task["status"], "review")
            self.assertTrue(any(f["created"] for f in attempt["diff_files"] if f["filename"] == "info/hours.html"))
            self.assertFalse(any(c["status"] == "fail" for c in attempt["auto_checks"]), attempt["auto_checks"])

            preview = attempt["staging_url_prefix"]
            live = "/site/s/open-city/live"
            link = '<a href="info/hours.html" class="button">Часы работы</a>'
            self.assertIn(link, request("GET", f"{preview}/index.html"))
            page = request("GET", f"{preview}/info/hours.html")
            self.assertEqual(page.count("<button "), 100)
            self.assertIn("repeat(10, minmax(0, 1fr))", page)
            self.assertNotIn(link, request("GET", f"{live}/index.html"))
            self.assertFalse((workspace / "info/hours.html").exists())

            (workspace / "info").mkdir()
            (workspace / "info/hours.html").touch()
            accept = f"{api_task}/attempts/1/accept"
            request("POST", accept, {}, status=409)
            (workspace / "info/hours.html").unlink()
            request("POST", accept, {})
            self.assertIn(link, request("GET", f"{live}/index.html"))
            self.assertEqual(request("GET", f"{live}/info/hours.html"), page)
            before = f"/site/s/open-city/before/{task['id']}"
            self.assertEqual(request("GET", f"{before}/index.html"), homepage)
            request("GET", f"{before}/info/hours.html", status=404)
            request("POST", f"{api_task}/rollback", {})
            self.assertEqual(request("GET", f"{live}/index.html"), homepage)
            self.assertFalse((workspace / "info/hours.html").exists())
