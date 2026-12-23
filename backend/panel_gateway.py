"""Same-origin access for the hosted panel; the team and demo servers stay on loopback."""

import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import threading
import time
from collections import deque
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


COOKIE = "__Host-nm-panel"
SESSION_TTL = 12 * 60 * 60
MAX_SESSIONS = 512
MAX_BODY = 2 * 1024 * 1024
PUBLIC_ASSETS = {"/", "/index.html", "/app.js", "/styles.css"}
TEAM_PROFILE = {"name": "Команда", "email": "team@example.invalid", "avatar": ""}
DEMO_PROFILE = {"name": "Демо-аккаунт", "email": "demo@example.invalid", "avatar": ""}
SITE_POLICY = (
    "sandbox allow-scripts; default-src 'none'; "
    "script-src https://yes0rr-notamedia-panel.loophole.site 'unsafe-inline'; "
    "style-src https://yes0rr-notamedia-panel.loophole.site 'unsafe-inline'; "
    "img-src https://yes0rr-notamedia-panel.loophole.site data:; connect-src 'none'; "
    "form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
)


def password_digest(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024 * 1024)


def session_header(token="", age=0):
    return f"{COOKIE}={token}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Lax"


class Access:
    def __init__(self, hash_file, team_port, demo_port):
        with open(hash_file, encoding="utf-8") as file:
            data = json.load(file)
        self.salt = bytes.fromhex(data["salt"])
        self.digest = bytes.fromhex(data["digest"])
        self.ports = {"team": team_port, "demo": demo_port}
        self.sessions = {}
        self.attempts = deque()
        self.lock = threading.Lock()

    def login(self, username, password):
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            return 400, None
        now = time.monotonic()
        with self.lock:
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 30:
                return 429, None
            self.attempts.append(now)
        valid = hmac.compare_digest(password_digest(password, self.salt), self.digest)
        if username != "team" or not valid:
            return 401, None
        return 200, self.issue("team")

    def issue(self, role):
        now = time.monotonic()
        with self.lock:
            self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
            if len(self.sessions) >= MAX_SESSIONS:
                # Demo traffic cannot evict an active team session.
                demo = next((key for key, value in self.sessions.items() if value[0] == "demo"), None)
                if demo is None:
                    return None
                del self.sessions[demo]
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (role, now + SESSION_TTL)
            return token

    def role(self, token):
        with self.lock:
            entry = self.sessions.get(token)
            return entry[0] if entry and entry[1] > time.monotonic() else None

    def revoke(self, token):
        with self.lock:
            self.sessions.pop(token, None)


def public_profile(role):
    return {"role": role, "profile": TEAM_PROFILE if role == "team" else DEMO_PROFILE if role == "demo" else None}


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def write_response(self, status, content, mime, *, cookie=None, preview=False):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        if preview:
            self.send_header("Content-Security-Policy", SITE_POLICY)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def json_response(self, status, data, cookie=None):
        self.write_response(
            status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", cookie=cookie
        )

    def read_body(self, limit):
        if self.headers.get("Transfer-Encoding") is not None:
            raise ValueError("Unsupported request encoding")
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > limit:
            raise ValueError("Request is too large")
        return self.rfile.read(length)

    def session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return cookie[COOKIE].value if COOKIE in cookie else ""

    def change_session(self, path, token):
        access = self.server.access
        if self.command == "DELETE" and path == "/api/session":
            access.revoke(token)
            self.json_response(200, public_profile(None), session_header())
            return
        if self.command != "POST":
            self.json_response(405, {"error": "Операция недоступна"})
            return
        role = "demo" if path == "/api/session/demo" else "team"
        if role == "demo":
            new_token = access.issue(role)
        else:
            try:
                payload = json.loads(self.read_body(4096))
                if not isinstance(payload, dict):
                    raise ValueError("Expected object")
            except (ValueError, UnicodeError):
                self.json_response(400, {"error": "Проверьте поля входа"})
                return
            status, new_token = access.login(payload.get("username"), payload.get("password"))
            if status != 200:
                error = "Слишком много попыток. Попробуйте через минуту." if status == 429 else "Неверный логин или пароль"
                self.json_response(status, {"error": error})
                return
        if not new_token:
            self.json_response(503, {"error": "Слишком много активных сеансов. Попробуйте позже."})
            return
        access.revoke(token)
        self.json_response(200, public_profile(role), session_header(new_token, SESSION_TTL))

    def proxy(self, role, preview):
        try:
            body = self.read_body(MAX_BODY) if self.command in {"POST", "PUT"} else None
        except ValueError:
            self.json_response(413, {"error": "Слишком большой запрос"})
            return
        connection = http.client.HTTPConnection("127.0.0.1", self.server.access.ports[role], timeout=205)
        try:
            connection.request(
                "GET" if self.command == "HEAD" else self.command,
                self.path,
                body=body,
                headers={"Content-Type": self.headers.get("Content-Type", "application/json")},
            )
            response = connection.getresponse()
            status, content, mime = response.status, response.read(), response.getheader("Content-Type")
        except (OSError, http.client.HTTPException):
            self.json_response(502, {"error": "Сервер панели не ответил"})
            return
        finally:
            connection.close()
        if preview and status == 200 and mime and mime.startswith("text/html"):
            content = self.inline_preview_assets(role, content)
        self.write_response(status, content, mime or "application/octet-stream", preview=preview)

    def inline_preview_assets(self, role, content):
        # A sandboxed page has an opaque origin, so its asset requests do not carry
        # the session cookie. Embed the two local assets from the same workspace.
        try:
            page = content.decode("utf-8")
        except UnicodeDecodeError:
            return content
        directory = urlsplit(self.path).path.rsplit("/", 1)[0]
        for filename, pattern, tag in (
            ("styles.css", r'<link\b[^>]*href=["\']styles\.css["\'][^>]*>', "style"),
            ("catalog.js", r'<script\b[^>]*src=["\']catalog\.js["\'][^>]*>\s*</script>', "script"),
        ):
            if not re.search(pattern, page, re.I):
                continue
            connection = http.client.HTTPConnection("127.0.0.1", self.server.access.ports[role], timeout=10)
            try:
                connection.request("GET", directory + "/" + filename)
                response = connection.getresponse()
                asset = response.read()
                if response.status != 200:
                    continue
                source = asset.decode("utf-8").replace("</" + tag, "<\\/" + tag)
                page = re.sub(pattern, lambda _: "<" + tag + ">" + source + "</" + tag + ">", page, flags=re.I)
            except (OSError, UnicodeDecodeError, http.client.HTTPException):
                continue
            finally:
                connection.close()
        return page.encode("utf-8")

    def dispatch(self):
        if self.headers.get("X-Forwarded-Proto") != "https":
            self.json_response(403, {"error": "Откройте сайт через HTTPS"})
            return
        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/") or self.path.startswith("//"):
            self.json_response(400, {"error": "Неверный адрес"})
            return
        path = parsed.path
        safe = self.command in {"GET", "HEAD"}
        if not safe and self.headers.get("Sec-Fetch-Site") != "same-origin":
            self.json_response(403, {"error": "Откройте панель в браузере"})
            return
        token = self.session_token()
        role = self.server.access.role(token)
        if path in {"/api/session", "/api/session/demo"}:
            if safe and path == "/api/session":
                self.json_response(200, public_profile(role))
            else:
                self.change_session(path, token)
            return
        if safe and path in PUBLIC_ASSETS:
            self.proxy("team", False)
            return
        if not role:
            self.json_response(401, {"error": "Сначала войдите в панель"})
            return
        self.proxy(role, path.startswith("/site/"))

    do_GET = dispatch
    do_HEAD = dispatch
    do_POST = dispatch
    do_PUT = dispatch
    do_DELETE = dispatch


def main():
    access = Access(
        os.environ["PANEL_PASSWORD_FILE"], int(os.environ.get("PANEL_TEAM_PORT", 8001)),
        int(os.environ.get("PANEL_DEMO_PORT", 8002)),
    )
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PANEL_GATEWAY_PORT", 18081))), Gateway)
    server.access = access
    print(f"Panel access is listening at {server.server_address}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
