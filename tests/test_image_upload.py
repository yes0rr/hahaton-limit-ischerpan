"""Тесты загрузки изображений из чата: POST /api/sites/<id>/uploads."""

import base64
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("VOICE_PRELOAD", "0")

from backend import db as db_mod  # noqa: E402
from backend import git_ops as git_mod  # noqa: E402
from backend import sandbox as sb_mod  # noqa: E402
from backend import server as srv_mod  # noqa: E402
from backend import uploads as up_mod  # noqa: E402

PNG_1x1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
JPG_MIN = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 32 + b"\xff\xd9"


def multipart(filename, data, field="file"):
    boundary = "----test" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("ascii")
    return body, f"multipart/form-data; boundary={boundary}"


class ImageUploadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.ws = tmp / "site_workspace"
        cls.staging = tmp / "site_staging"
        cls.projects = tmp / "site_projects"
        from unittest import mock
        cls.patches = [
            mock.patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False),
            mock.patch.object(db_mod, "DB_PATH", tmp / "uploads.sqlite3"),
            mock.patch.object(sb_mod, "SITE_WORKSPACE_DIR", cls.ws),
            mock.patch.object(sb_mod, "SITE_STAGING_DIR", cls.staging),
            mock.patch.object(sb_mod, "SITE_PROJECTS_DIR", cls.projects),
            mock.patch.object(git_mod, "SITE_WORKSPACE_DIR", cls.ws),
            mock.patch.object(git_mod, "SITE_STAGING_DIR", cls.staging),
            mock.patch.object(git_mod, "SITE_PROJECTS_DIR", cls.projects),
            mock.patch.object(srv_mod, "SITE_STAGING_DIR", cls.staging),
            mock.patch.object(srv_mod, "SITE_WORKSPACE_DIR", cls.ws),
        ]
        for p in cls.patches:
            p.start()
        db_mod.init_db()
        db_mod.seed_preset_messages()
        git_mod.ensure_workspace_initialized(sb_mod.PRIMARY_SITE_SLUG)

        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.AppHandler)
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.cookie_a = cls._register("img_a_" + uuid.uuid4().hex[:6] + "@example.com")
        cls.cookie_b = cls._register("img_b_" + uuid.uuid4().hex[:6] + "@example.com")

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        for p in reversed(cls.patches):
            p.stop()
        cls._tmp.cleanup()

    @classmethod
    def _req(cls, method, path, body=b"", headers=None, cookie=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=20)
        hdrs = dict(headers or {})
        if cookie:
            hdrs["Cookie"] = cookie
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        h = {k: v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, raw, h

    @classmethod
    def _json(cls, method, path, body=None, cookie=None):
        st, raw, h = cls._req(method, path, b"" if body is None else body, cookie=cookie)
        try:
            return st, json.loads(raw.decode("utf-8")), h
        except Exception:
            return st, {}, h

    @classmethod
    def _register(cls, email):
        st, raw, h = cls._req("POST", "/api/register", {"name": "Тест Загрузки", "email": email, "password": "StrongPassword123!"})
        assert st in (200, 201), (st, raw)
        return h.get("Set-Cookie", "").split(";", 1)[0]

    def _upload(self, filename, data, site_id=1, cookie="A"):
        body, ct = multipart(filename, data)
        ck = self.cookie_a if cookie == "A" else cookie
        st, raw, h = self._req("POST", f"/api/sites/{site_id}/uploads", body, {"Content-Type": ct}, cookie=ck)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = {}
        return st, parsed

    def test_upload_png_and_jpg_saved_and_served(self):
        for name, data, mime in (("Фото Кота.PNG", PNG_1x1, "image/png"), ("photo.jpg", JPG_MIN, "image/jpeg")):
            st, res = self._upload(name, data)
            self.assertEqual(st, 201, res)
            self.assertTrue(res["path"].startswith("assets/uploads/"), res)
            self.assertNotIn("..", res["path"])
            self.assertEqual(res["url"], "/site/s/open-city/live/" + res["path"])
            saved = self.ws / res["path"]
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.read_bytes(), data)
            st2, raw, h = self._req("GET", res["url"], cookie=self.cookie_a)
            self.assertEqual(st2, 200)
            self.assertEqual(raw, data)
            self.assertEqual(h.get("Content-Type"), mime)
        if name.startswith("Фото"):
            pass
        # кириллица транслитерируется
        st, res = self._upload("Фото Кота.png", PNG_1x1)
        self.assertTrue(Path(res["path"]).name.startswith("foto-kota-"), res)
        # загрузка зафиксирована в git, рабочая копия чистая
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.ws, capture_output=True, text=True).stdout
        self.assertEqual(status.strip(), "")
        tracked = subprocess.run(["git", "ls-files", "assets/uploads"], cwd=self.ws, capture_output=True, text=True).stdout
        self.assertIn(res["path"], tracked)

    def test_path_traversal_filename_is_sanitized(self):
        st, res = self._upload("../../evil.png", PNG_1x1)
        self.assertEqual(st, 201, res)
        self.assertEqual(Path(res["path"]).parent.as_posix(), "assets/uploads")
        self.assertFalse((self.ws.parent / "evil.png").exists())

    def test_unauthorized_401(self):
        body, ct = multipart("a.png", PNG_1x1)
        st, raw, _ = self._req("POST", "/api/sites/1/uploads", body, {"Content-Type": ct})
        self.assertEqual(st, 401)

    def test_invalid_types_400(self):
        st, res = self._upload("notes.txt", b"hello world")
        self.assertEqual(st, 400, res)
        st, res = self._upload("fake.png", b"<html><script>alert(1)</script></html>")
        self.assertEqual(st, 400, res)
        # По коммиту 1fc3817 реальный формат изображения определяется по magic bytes:
        # валидный PNG с расширением .jpg принимается и сохраняется как .png.
        st, res = self._upload("mismatch.jpg", PNG_1x1)
        self.assertEqual(st, 201, res)
        self.assertEqual(res.get("mime"), "image/png", res)
        self.assertTrue(str(res.get("path", "")).endswith(".png"), res)
        st, res = self._upload("vector.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")
        self.assertEqual(st, 400, res)

    def test_oversized_413(self):
        big = PNG_1x1 + b"\x00" * (5 * 1024 * 1024 + 10)
        st, res = self._upload("big.png", big)
        self.assertEqual(st, 413, res)

    def test_unknown_site_404_and_foreign_site(self):
        st, res = self._upload("a.png", PNG_1x1, site_id=99999)
        self.assertEqual(st, 404, res)
        # Пользователь B создаёт свой сайт; A не должен иметь к нему доступа
        st, site, _ = self._json("POST", "/api/sites", {"name": "Сайт B", "domain": "b.example"}, cookie=self.cookie_b)
        self.assertIn(st, (200, 201), site)
        st, res = self._upload("a.png", PNG_1x1, site_id=site["id"], cookie=self.cookie_a)
        self.assertIn(st, (403, 404), res)
        st, res = self._upload("b.png", PNG_1x1, site_id=site["id"], cookie=self.cookie_b)
        self.assertEqual(st, 201, res)
        ws_b = sb_mod.get_site_workspace_dir(site["slug"])
        self.assertTrue((ws_b / res["path"]).is_file())
        self.assertTrue(res["url"].startswith(f"/site/s/{site['slug']}/live/assets/uploads/"))

    def test_uploaded_image_present_in_staging_and_demo_agent_inserts_it(self):
        st, up = self._upload("banner.png", PNG_1x1)
        self.assertEqual(st, 201, up)
        msg = f"Добавь моё фото на главную страницу\n\n[Изображение: {up['path']} | banner.png]"
        st, task, _ = self._json("POST", "/api/tasks", {"site_id": 1, "source_message": msg}, cookie=self.cookie_a)
        self.assertIn(st, (200, 201), task)
        tid = task["id"]
        st, _, _ = self._json("PUT", f"/api/tasks/{tid}", {
            "title": "Добавить фото", "page": "index.html", "files": ["index.html"],
            "change": msg, "expected_result": "Фото на главной", "acceptance_checks": ["Фото видно"],
            "human_confirmed": True, "unresolved_critical_questions": [],
        }, cookie=self.cookie_a)
        self.assertEqual(st, 200)
        st, run, _ = self._json("POST", f"/api/tasks/{tid}/run-agent", {"mode": "demo"}, cookie=self.cookie_a)
        self.assertEqual(st, 200, run)
        st, detail, _ = self._json("GET", f"/api/tasks/{tid}", cookie=self.cookie_a)
        self.assertTrue(detail["attempts"], detail)
        att = detail["attempts"][-1]["number"]
        staging_img = self.staging / f"task_{tid}" / f"attempt_{att}" / up["path"]
        self.assertTrue(staging_img.is_file(), staging_img)
        self.assertEqual(staging_img.read_bytes(), PNG_1x1)
        staged_html = (self.staging / f"task_{tid}" / f"attempt_{att}" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'src="{up["path"]}"', staged_html)
        st, raw, h = self._req("GET", f"/site/s/open-city/staging/{tid}/{att}/{up['path']}", cookie=self.cookie_a)
        self.assertEqual(st, 200)
        self.assertEqual(raw, PNG_1x1)


if __name__ == "__main__":
    unittest.main()
