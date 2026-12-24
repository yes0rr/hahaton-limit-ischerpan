"""Тесты серверного распознавания речи (/api/voice/status, /api/voice/transcribe).

Запускаются без загрузки модели Whisper: проверяют авторизацию (401),
валидацию тела и лимит 10 МБ (400/413), отсутствие faster-whisper (503),
а также приём сырого аудио и multipart/form-data.
"""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("VOICE_PRELOAD", "0")

from backend import db as backend_db  # noqa: E402
from backend import server as backend_server  # noqa: E402
from backend import speech as backend_speech  # noqa: E402


class VoiceEndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._orig_db_path = backend_db.DB_PATH
        backend_db.DB_PATH = Path(cls._tmp.name) / "voice_test.db"
        backend_db.init_db()

        class _TestServer(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        cls.httpd = _TestServer(("127.0.0.1", 0), backend_server.AppHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

        # Регистрируем тестового пользователя и сохраняем сессионную куку
        with mock.patch.object(backend_server, "check_register_rate_limit", return_value=True):
            status, data, headers = cls._raw_request(
                "POST",
                "/api/register",
                body=json.dumps({
                    "email": "voice_tester@example.com",
                    "name": "Voice Tester",
                    "password": "StrongPassword123!",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        assert status in (200, 201), f"register failed: {status} {data}"
        set_cookie = headers.get("Set-Cookie", "")
        cls.auth_cookie = set_cookie.split(";", 1)[0]
        assert cls.auth_cookie, "Expected session cookie"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        backend_db.DB_PATH = cls._orig_db_path
        cls._tmp.cleanup()

    @classmethod
    def _raw_request(cls, method: str, path: str, body: bytes = b"", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=15)
        try:
            hdrs = dict(headers or {})
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = raw
            return resp.status, parsed, dict(resp.getheaders())
        finally:
            conn.close()

    def test_status_requires_auth(self):
        status, data, _ = self._raw_request("GET", "/api/voice/status")
        self.assertEqual(status, 401)
        self.assertIn("error", data)

    def test_transcribe_requires_auth(self):
        status, data, _ = self._raw_request(
            "POST",
            "/api/voice/transcribe",
            body=b"fake-audio",
            headers={"Content-Type": "audio/webm"},
        )
        self.assertEqual(status, 401)
        self.assertIn("error", data)

    def test_status_returns_info_when_authenticated(self):
        status, data, _ = self._raw_request(
            "GET",
            "/api/voice/status",
            headers={"Cookie": self.auth_cookie},
        )
        self.assertEqual(status, 200)
        self.assertIn("available", data)
        self.assertIn("model", data)
        self.assertEqual(data["max_bytes"], backend_speech.MAX_AUDIO_BYTES)
        self.assertEqual(data["max_duration_sec"], 60)

    def test_empty_body_returns_400(self):
        status, data, _ = self._raw_request(
            "POST",
            "/api/voice/transcribe",
            body=b"",
            headers={"Cookie": self.auth_cookie, "Content-Type": "audio/webm"},
        )
        self.assertEqual(status, 400)
        self.assertIn("Пустой", data.get("error", ""))

    def test_oversized_body_returns_413(self):
        # Отправляем заголовок Content-Length больше 10 МБ без передачи всего буфера
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/api/voice/transcribe")
            conn.putheader("Cookie", self.auth_cookie)
            conn.putheader("Content-Type", "audio/webm")
            conn.putheader("Content-Length", str(backend_speech.MAX_AUDIO_BYTES + 1))
            conn.endheaders()
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 413)
            self.assertIn("10 МБ", data.get("error", ""))
        finally:
            conn.close()

    def test_missing_library_returns_503(self):
        with mock.patch.object(backend_speech, "is_library_installed", return_value=False):
            status, data, _ = self._raw_request(
                "POST",
                "/api/voice/transcribe",
                body=b"dummy-bytes",
                headers={"Cookie": self.auth_cookie, "Content-Type": "audio/webm"},
            )
            self.assertEqual(status, 503)
            self.assertIn("распознавание речи недоступно", data.get("error", ""))
        self.assertNotIn("pip install", data.get("error", ""))

    def test_corrupted_audio_returns_400(self):
        if not backend_speech.is_library_installed():
            self.skipTest("faster-whisper not installed")
        status, data, _ = self._raw_request(
            "POST",
            "/api/voice/transcribe",
            body=b"not-valid-audio-data-at-all",
            headers={"Cookie": self.auth_cookie, "Content-Type": "audio/webm"},
        )
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_raw_and_multipart_audio_accepted(self):
        fake_res = {
            "text": "Поменяй текст на кнопке",
            "language": "ru",
            "duration_sec": 2.5,
            "elapsed_ms": 420,
            "model": "small",
        }
        with mock.patch.object(backend_server, "transcribe_audio", return_value=fake_res) as mocked:
            # 1. Сырой аудио-поток
            status, data, _ = self._raw_request(
                "POST",
                "/api/voice/transcribe?lang=ru",
                body=b"RAW_WEBM_BYTES",
                headers={"Cookie": self.auth_cookie, "Content-Type": "audio/webm"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(data["text"], fake_res["text"])
            self.assertEqual(mocked.call_args.args[0], b"RAW_WEBM_BYTES")

            # 2. multipart/form-data
            boundary = "----VoiceTestBoundary"
            mp_body = (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="audio"; filename="clip.webm"\r\n'
                "Content-Type: audio/webm\r\n\r\n"
                "MULTIPART_AUDIO_BYTES\r\n"
                f"--{boundary}--\r\n"
            ).encode("utf-8")
            status2, data2, _ = self._raw_request(
                "POST",
                "/api/voice/transcribe",
                body=mp_body,
                headers={
                    "Cookie": self.auth_cookie,
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                },
            )
            self.assertEqual(status2, 200)
            self.assertEqual(data2["text"], fake_res["text"])
            self.assertEqual(mocked.call_args.args[0], b"MULTIPART_AUDIO_BYTES")


if __name__ == "__main__":
    unittest.main()
