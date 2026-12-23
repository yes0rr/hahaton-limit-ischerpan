"""Transparent reverse proxy for the hosted panel (no roles; DB accounts in server.py)."""

import base64
import http.client
import json
import logging
import os
import re
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urljoin, urlsplit

logger = logging.getLogger(__name__)


MAX_BODY = 12 * 1024 * 1024
FORWARDED_REQUEST_HEADERS = (
    "Content-Type",
    "Cookie",
    "Accept",
    "Origin",
    "Referer",
    "User-Agent",
    "X-Forwarded-Proto",
    "X-Forwarded-For",
)
FORWARDED_RESPONSE_HEADERS = (
    "Content-Type",
    "Cache-Control",
    "Location",
)


def build_site_policy() -> str:
    origin = os.environ.get("PANEL_ORIGIN", "").strip().rstrip("/")
    src = origin if origin else "'self'"
    return (
        "sandbox allow-scripts; default-src 'none'; "
        f"script-src {src} 'unsafe-inline'; "
        f"style-src {src} 'unsafe-inline'; "
        f"img-src {src} data:; font-src data:; connect-src 'none'; "
        "form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
    )


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def write_response(
        self,
        status,
        content,
        mime,
        *,
        extra_headers=None,
        set_cookies=None,
        preview=False,
    ):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        has_cache_control = False
        if extra_headers:
            for k, v in extra_headers:
                if k.lower() == "content-type":
                    continue
                if k.lower() == "cache-control":
                    has_cache_control = True
                self.send_header(k, v)
        if not has_cache_control:
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if set_cookies:
            for cookie in set_cookies:
                self.send_header("Set-Cookie", cookie)
        if preview:
            self.send_header("Content-Security-Policy", build_site_policy())
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def json_response(self, status, data):
        self.write_response(
            status,
            json.dumps(data, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def read_body(self, limit):
        if self.headers.get("Transfer-Encoding") is not None:
            raise ValueError("Unsupported request encoding")
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > limit:
            raise ValueError("Request is too large")
        return self.rfile.read(length) if length > 0 else b""

    def proxy(self, preview: bool, backend_port: int, mode_cookie=None):
        try:
            body = (
                self.read_body(MAX_BODY)
                if self.command in {"POST", "PUT", "PATCH", "DELETE"}
                else None
            )
        except ValueError:
            self.json_response(413, {"error": "Слишком большой запрос"})
            return

        req_headers = {}
        for name in FORWARDED_REQUEST_HEADERS:
            val = self.headers.get(name)
            if val is not None:
                req_headers[name] = val

        connection = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=205)
        try:
            connection.request(
                "GET" if self.command == "HEAD" else self.command,
                self.path,
                body=body,
                headers=req_headers,
            )
            response = connection.getresponse()
            status = response.status
            content = response.read()
            mime = response.getheader("Content-Type") or "application/octet-stream"
            set_cookies = response.headers.get_all("Set-Cookie") or []
            extra_headers = []
            for h in FORWARDED_RESPONSE_HEADERS:
                val = response.getheader(h)
                if val is not None:
                    extra_headers.append((h, val))
        except (OSError, http.client.HTTPException):
            self.json_response(502, {"error": "Сервер панели не ответил"})
            return
        finally:
            connection.close()

        if preview and status == 200 and mime.startswith("text/html"):
            content = self.inline_preview_assets(
                content, req_headers.get("Cookie"), backend_port
            )

        if mode_cookie and 200 <= status < 300:
            set_cookies.append(mode_cookie)

        self.write_response(
            status,
            content,
            mime,
            extra_headers=extra_headers,
            set_cookies=set_cookies,
            preview=preview,
        )

    def inline_preview_assets(
        self, content: bytes, cookie_header=None, backend_port=None
    ) -> bytes:
        # A sandboxed page has an opaque origin, so its asset requests do not carry
        # the session cookie. Embed local assets from the same workspace.
        try:
            page = content.decode("utf-8")
        except UnicodeDecodeError:
            return content
        asset_headers = {"Cookie": cookie_header} if cookie_header else {}
        path = urlsplit(self.path).path
        match = re.match(r"^(/site/(?:s/[^/]+/)?(?:live/|staging/\d+/\d+/))", path)
        if not match:
            return content
        prefix = match[1]
        base = "http://local" + path
        count = 0

        def asset(reference, relative_to):
            nonlocal count
            if reference.startswith("/") and not reference.startswith("//"):
                reference = prefix + reference.lstrip("/")
            parsed = urlsplit(urljoin(relative_to, reference))
            if (
                parsed.scheme != "http"
                or parsed.netloc != "local"
                or not parsed.path.startswith(prefix)
                or count >= 50
            ):
                return None
            count += 1
            connection = http.client.HTTPConnection(
                "127.0.0.1", backend_port or self.server.backend_port, timeout=10
            )
            try:
                connection.request("GET", parsed.path, headers=asset_headers)
                response = connection.getresponse()
                data = response.read(2 * 1024 * 1024 + 1)
                if response.status == 200 and len(data) <= 2 * 1024 * 1024:
                    return (
                        data,
                        (response.getheader("Content-Type") or "").split(";")[0],
                        "http://local" + parsed.path,
                    )
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()

        def css_url(m, relative_to):
            result = asset(m.group(2), relative_to)
            if not result:
                return m.group(0)
            data, mime, _ = result
            if not (
                mime.startswith(("image/", "font/"))
                or mime in {"application/font-woff", "application/vnd.ms-fontobject"}
            ):
                return m.group(0)
            return (
                'url("data:'
                + mime
                + ";base64,"
                + base64.b64encode(data).decode("ascii")
                + '")'
            )

        def stylesheet(m):
            result = asset(m.group(2), base)
            if not result or result[1] != "text/css":
                return m.group(0)
            try:
                source = result[0].decode("utf-8")
            except UnicodeDecodeError:
                return m.group(0)
            source = re.sub(
                r"url\(\s*([\"']?)([^\"')]+)\1\s*\)",
                lambda x: css_url(x, result[2]),
                source,
                flags=re.IGNORECASE,
            )
            return (
                "<style>"
                + re.sub(r"</style", r"<\\/style", source, flags=re.IGNORECASE)
                + "</style>"
            )

        def script(m):
            result = asset(m.group(2), base)
            if not result or result[1] not in {
                "application/javascript",
                "text/javascript",
            }:
                return m.group(0)
            try:
                source = result[0].decode("utf-8")
            except UnicodeDecodeError:
                return m.group(0)
            module = re.search(
                r'\btype\s*=\s*["\']module["\']', m.group(0), re.IGNORECASE
            )
            opening = '<script type="module">' if module else "<script>"
            return (
                opening
                + re.sub(r"</script", r"<\\/script", source, flags=re.IGNORECASE)
                + "</script>"
            )

        def image(m):
            result = asset(m.group(3), base)
            if not result or not result[1].startswith("image/"):
                return m.group(0)
            return (
                m.group(1)
                + m.group(2)
                + "data:"
                + result[1]
                + ";base64,"
                + base64.b64encode(result[0]).decode("ascii")
                + m.group(2)
            )

        page = re.sub(
            r'<link\b(?=[^>]*\brel=["\']stylesheet["\'])[^>]*\bhref=(["\'])([^"\']+)\1[^>]*>',
            stylesheet,
            page,
            flags=re.IGNORECASE,
        )
        page = re.sub(
            r'<script\b[^>]*\bsrc=(["\'])([^"\']+)\1[^>]*>\s*</script>',
            script,
            page,
            flags=re.IGNORECASE,
        )
        page = re.sub(
            r'(<img\b[^>]*\bsrc=)(["\'])([^"\']+)\2', image, page, flags=re.IGNORECASE
        )
        page = re.sub(
            r'(<a\b[^>]*\bhref=["\'])/(?!/)([^"\']+)',
            lambda m: m.group(1) + prefix + m.group(2),
            page,
            flags=re.IGNORECASE,
        )
        return page.encode("utf-8")

    def dispatch(self):
        require_https = os.environ.get(
            "PANEL_REQUIRE_HTTPS", "1"
        ).strip().lower() not in ("0", "false", "no")
        if require_https and self.headers.get("X-Forwarded-Proto") != "https":
            self.json_response(403, {"error": "Откройте сайт через HTTPS"})
            return
        parsed = urlsplit(self.path)
        if (
            parsed.scheme
            or parsed.netloc
            or not parsed.path.startswith("/")
            or self.path.startswith("//")
        ):
            self.json_response(400, {"error": "Неверный адрес"})
            return
        path = parsed.path
        safe = self.command in {"GET", "HEAD", "OPTIONS"}
        sec_fetch = self.headers.get("Sec-Fetch-Site")
        if not safe and sec_fetch and sec_fetch != "same-origin":
            self.json_response(403, {"error": "Откройте панель в браузере"})
            return
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except (CookieError, ValueError, TypeError):
            cookie = SimpleCookie()
        demo = cookie.get("nm_demo_mode")
        use_demo = demo is not None and demo.value == "1"
        marker = None
        is_https = (
            self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower()
            == "https"
        )
        secure_attr = "; Secure" if is_https else ""
        if path == "/api/demo-login" and self.command == "POST":
            use_demo = True
            marker = f"nm_demo_mode=1; Path=/; Max-Age=604800{secure_attr}; HttpOnly; SameSite=Lax"
        elif path in {"/api/login", "/api/register"} and self.command == "POST":
            use_demo = False
            marker = (
                f"nm_demo_mode=; Path=/; Max-Age=0{secure_attr}; HttpOnly; SameSite=Lax"
            )
        elif path == "/api/logout" and self.command == "POST":
            marker = (
                f"nm_demo_mode=; Path=/; Max-Age=0{secure_attr}; HttpOnly; SameSite=Lax"
            )
        port = self.server.demo_port if use_demo else self.server.backend_port
        self.proxy(
            preview=path.startswith("/site/"), backend_port=port, mode_cookie=marker
        )

    do_GET = dispatch
    do_HEAD = dispatch
    do_POST = dispatch
    do_PUT = dispatch
    do_PATCH = dispatch
    do_DELETE = dispatch
    do_OPTIONS = dispatch


def main():
    backend_port = int(
        os.environ.get("PANEL_BACKEND_PORT")
        or os.environ.get("PANEL_TEAM_PORT")
        or 8001
    )
    gateway_port = int(os.environ.get("PANEL_GATEWAY_PORT", "18081"))
    server = ThreadingHTTPServer(("127.0.0.1", gateway_port), Gateway)
    server.backend_port = backend_port
    server.demo_port = int(os.environ.get("PANEL_DEMO_PORT", "8002"))
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    logger.info(
        "Panel proxy is listening at %s -> 127.0.0.1:%s",
        server.server_address,
        backend_port,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
