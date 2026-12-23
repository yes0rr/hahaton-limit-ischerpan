"""Extract a small text sample from a public HTTPS reference."""

import http.client
import ipaddress
import re
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import quote, urlsplit


class ReferenceText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tag = None
        self.current = []
        self.fragments = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"}:
            self.skip_depth += 1
        if not self.skip_depth and tag in {"title", "h1", "h2", "h3", "h4", "summary"}:
            self.tag = tag
            self.current = []

    def handle_data(self, data):
        if self.tag and not self.skip_depth:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag in {"script", "style", "template", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        if tag == self.tag and not self.skip_depth:
            content = " ".join("".join(self.current).split())[:120]
            if content and len(self.fragments) < 14:
                self.fragments.append(f"{tag}: {content}")
            self.tag = None


def public_address(host):
    # Resolve once, permit only public IPv4 addresses and pin the connection to one of them.
    records = socket.getaddrinfo(
        host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM
    )
    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError("Reference host must resolve to a public address")
    return str(addresses[0])


class PublicHttps(http.client.HTTPSConnection):
    def connect(self):
        connection = socket.create_connection(
            (public_address(self.host), 443), self.timeout
        )
        try:
            self.sock = ssl.create_default_context().wrap_socket(
                connection, server_hostname=self.host
            )
        except BaseException:
            connection.close()
            raise


def reference_excerpt(request, answers):
    instruction = " ".join(
        [
            request,
            *(
                item.get("answer", "")
                for item in answers
                if isinstance(item.get("answer"), str)
            ),
        ]
    )
    match = re.search(r'https://[^\s<>"«»]+', instruction, re.IGNORECASE)
    if not match or not re.search(
        r"референс|пример|по образц|как (?:у|на)|ориентир|по аналогии",
        instruction,
        re.IGNORECASE,
    ):
        return None

    result = {"status": "unavailable"}
    connection = None
    try:
        url = urlsplit(match[0].rstrip(".,!?):"))
        if (
            not url.hostname
            or "." not in url.hostname
            or url.username is not None
            or url.port not in {None, 443}
        ):
            return result
        host = url.hostname.encode("idna").decode("ascii")
        connection = PublicHttps(host, port=443, timeout=4)
        path = quote(url.path or "/", safe="/%:@!$&'()*+,;=-._~")
        connection.request(
            "GET",
            path,
            headers={"Accept": "text/html", "User-Agent": "Notamedia-Reference/1.0"},
        )
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            return result
        size = 0
        deadline = time.monotonic() + 3
        chunks = []
        while size < 128 * 1024 and time.monotonic() < deadline:
            chunk = response.read1(min(8192, 128 * 1024 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        page = ReferenceText()
        page.feed(
            b"".join(chunks).decode(
                response.headers.get_content_charset() or "utf-8", errors="replace"
            )
        )
        if page.fragments:
            result = {"status": "sample", "headings": "\n".join(page.fragments)[:1050]}
    except (OSError, ValueError, LookupError, http.client.HTTPException):
        pass
    finally:
        if connection is not None:
            connection.close()
    return result
