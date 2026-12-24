"""Handle explicit requests to link an existing local stylesheet."""

import posixpath
import re
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit


_CSS = r'["«]?([\w/-][\w./-]*\.css)["»]?'
_PAGE = r'["«]?([\w/-][\w./-]*\.html?)["»]?'
_REQUEST = re.compile(r"(?:подключи(?:те|ть)?|добавь(?:те)?)\s+" + _CSS + r"\s+(?:к|в)\s+" + _PAGE + r"\s*[.!]?", re.I)
_CARD = re.compile(r"в\s+" + _PAGE + r"\s+добавить\s+ссылку\s+на\s+" + _CSS + r"\s+в\s+секцию\s+<head>\s*\.?", re.I)


def requested_link(task):
    source = _REQUEST.fullmatch((task.get("source_message") or "").strip())
    if not source or any(
        part in {"", ".", ".."} or part.startswith(".")
        for path in source.groups() for part in path.split("/")
    ):
        return None
    change = (task.get("change") or "").strip()
    if change and change != source[0]:
        existing_card = _CARD.fullmatch(change)
        if not existing_card or existing_card.groups()[::-1] != source.groups():
            return None
    return source.groups()


class _Markup(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.offsets = [0, *(match.end() for match in re.finditer("\n", source))]
        self.style_urls = []
        self.document_start = 0
        self.html_open_end = None
        self.head_open_end = None
        self.head_close = None
        self.has_body = False
        self.has_base = False
        self.feed(source)
        self.close()

    def position(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_decl(self, decl):
        if decl.casefold().startswith("doctype"):
            self.document_start = self.position() + len(decl) + 3

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "html"}:
            end = self.position() + len(self.get_starttag_text())
            if tag == "head":
                self.head_open_end = end
            else:
                self.html_open_end = end
        elif tag == "body":
            self.has_body = True
        elif tag == "base" and dict(attrs).get("href"):
            self.has_base = True
        elif tag == "link":
            attrs = dict(attrs)
            if "stylesheet" in (attrs.get("rel") or "").casefold().split() and attrs.get("href"):
                self.style_urls.append(attrs["href"])

    def handle_endtag(self, tag):
        if tag == "head":
            self.head_close = self.position()


def local_stylesheets(doc, page, files=None):
    directory = posixpath.dirname(page) or "."
    linked = []
    for href in doc.style_urls:
        try:
            url = urlsplit(href)
        except ValueError:
            continue
        if not url.scheme and not url.netloc and not url.path.startswith("/"):
            path = posixpath.normpath(posixpath.join(directory, unquote(url.path)))
            if path not in linked and (files is None or path in files):
                linked.append(path)
    return linked


def connect_stylesheet(source, page, stylesheet, *, allow_existing=False):
    """Return updated HTML or raise ValueError with an actionable diagnostic."""
    doc = _Markup(source)
    if doc.has_base:
        raise ValueError(f"В {page} уже задан базовый адрес <base>. Уточните адрес для подключения стиля.")
    if stylesheet in local_stylesheets(doc, page):
        if allow_existing:
            return source
        raise ValueError(f"Файл {stylesheet} уже подключён к {page}.")
    directory = posixpath.dirname(page) or "."
    href = quote(posixpath.relpath(stylesheet, directory), safe="/.")
    link = f'<link rel="stylesheet" href="{href}">'
    if doc.head_close is not None:
        at = doc.head_close
        line_start = source.rfind("\n", 0, at) + 1
        indent = source[line_start:at]
        if not indent.strip():
            return source[:line_start] + f"{indent}  {link}\n" + source[line_start:]
        return source[:at] + f"\n  {link}\n" + source[at:]
    if doc.head_open_end is not None:
        at = doc.head_open_end
        return source[:at] + f"\n  {link}" + source[at:]
    head = f"<head>\n  {link}\n</head>\n"
    if doc.html_open_end is not None:
        at = doc.html_open_end
        return source[:at] + "\n" + head + source[at:]
    before, body = source[:doc.document_start], source[doc.document_start:]
    if not doc.has_body:
        body = f"<body>\n{body}\n</body>"
    return (before or "<!doctype html>") + f"\n<html>\n{head}{body}\n</html>\n"
