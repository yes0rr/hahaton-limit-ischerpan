"""Helpers for explicit new-page requests from the local editor."""

import html
import posixpath
import re
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit


_QUOTED = r'[«"“]([^»"”\n]+)[»"”]'
_BELOW_LINK = re.compile(
    r"(?:под|после)\s+(?:кнопкой|кнопки|ссылкой|ссылки)\s*" + _QUOTED
    + r"[^.!?\n]{0,100}?\b(?:с\s+текстом|с\s+надписью)\s*" + _QUOTED,
    re.I,
)
_HOME = re.compile(r"(?:главн\w+\s+страниц|главной\b|\bindex\.html?\b)", re.I)
_MENU_LINK = re.compile(r"\bв\s+(?:навигацию|меню)\s+ссылк\w*\s*" + _QUOTED, re.I)
_BLANK_BUTTONS = re.compile(r"\b(\d{1,3})\s+(?:[а-яё]+\s+){0,3}кнопок\b", re.I)
_GRID_SIZE = re.compile(
    r"\b(\d{1,2})\s*(?:[xх×]|на\s+|в\s+ширину\s+и\s+)\s*(\d{1,2})\b",
    re.I,
)
_HEADING = re.compile(
    r"(?:\bзаголов(?:ок|ком|ка)\s*(?:[:—-]\s*)?" + _QUOTED
    + "|" + _QUOTED + r"\s+(?:как|в\s+качестве)\s+заголов(?:ок|ка)\b)",
    re.I,
)
BUTTON_GRID_MARKER = "<!-- button-grid -->"


def home_page(files):
    return next((name for name in files if name.casefold() in {"index.html", "index.htm"}), None)


def home_link(request):
    match = _BELOW_LINK.search(request)
    if match and _HOME.search(request):
        return match.groups()
    return None


def links_from_home(request):
    return bool(_HOME.search(request) and re.search(
        r"ссылк\w*|(?:кнопк\w*|пункт\w*)[^.!?\n]{0,80}(?:вед\w*|переход\w*|открыв\w*)",
        request, re.I,
    ))


def home_menu_link(request):
    match = _MENU_LINK.search(request)
    if match and _HOME.search(request):
        return match[1]
    return None


def menu_link_requested(request):
    return bool(re.search(
        r"\bссылк\w*[^.!?\n]{0,80}\b(?:в меню|в шапк\w*|в навигаци\w*)"
        r"|\b(?:в меню|в шапк\w*|в навигаци\w*)[^.!?\n]{0,40}\bссылк\w*",
        request, re.I,
    ))


def menu_updates(files, target, request):
    heading = heading_match(request)
    label = home_menu_link(request)
    if not label and heading:
        label = heading[1] or heading[2]
    label = label or posixpath.splitext(posixpath.basename(target))[0]
    return {
        name: updated
        for name, content in files.items()
        if name != target and name.lower().endswith((".html", ".htm"))
        and not links_to(content, name, target)
        and (updated := insert_menu_link(content, name, target, label))
    }


class _PageLinks(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.line_offsets = [0, *(m.end() for m in re.finditer("\n", source))]
        self.current = None
        self.links = []
        self.nav_ends = []
        self.menu_ends = []
        self.in_nav = False
        self.feed(source)

    def source_offset(self):
        line, column = self.getpos()
        return self.line_offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self.in_nav = True
        if tag in {"a", "button"}:
            self.current = (tag, dict(attrs), [], self.source_offset())

    def handle_data(self, data):
        if self.current:
            self.current[2].append(data)

    def handle_endtag(self, tag):
        if tag == "nav":
            self.nav_ends.append(self.source_offset())
            self.in_nav = False
        if self.in_nav and tag in {"ul", "ol"}:
            self.menu_ends.append(self.source_offset())
        if self.current and tag == self.current[0]:
            _, attrs, parts, start = self.current
            end = self.source.index(">", self.source_offset()) + 1
            self.links.append((attrs, " ".join("".join(parts).split()), start, end))
            self.current = None


def link_anchors(content, label):
    label = " ".join(label.casefold().split())
    return [
        (attrs, start, end) for attrs, visible, start, end in _PageLinks(content).links
        if visible.casefold().rstrip(" ↗→›»➜") == label
    ]


def insert_link_below(content, target, page, anchor_label, label):
    [(attrs, start, end)] = link_anchors(content, anchor_label)
    relative = posixpath.relpath(target, posixpath.dirname(page) or ".")
    href = quote(relative, safe="/.")
    styling = "".join(
        f' {key}="{html.escape(attrs[key], quote=True)}"'
        for key in ("class", "style") if attrs.get(key)
    )
    indent = re.match(r"[ \t]*", content[content.rfind("\n", 0, start) + 1:start]).group()
    link = f'<a href="{href}"{styling}>{html.escape(label)}</a>'
    return content[:end] + f"\n{indent}<br>\n{indent}{link}" + content[end:]


def links_to(content, page, target):
    for attrs, _, _, _ in _PageLinks(content).links:
        href = attrs.get("href") or ""
        try:
            parts = urlsplit(href)
        except ValueError:
            continue
        if parts.scheme or parts.netloc or not parts.path:
            continue
        destination = posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(parts.path)))
        if destination == target:
            return True
    return False


def insert_menu_link(content, page, target, label):
    parsed = _PageLinks(content)
    if len(parsed.nav_ends) != 1 or len(parsed.menu_ends) > 1:
        return None
    position = (parsed.menu_ends or parsed.nav_ends)[0]
    relative = posixpath.relpath(target, posixpath.dirname(page) or ".")
    link = f'<a href="{quote(relative, safe="/.")}">{html.escape(label)}</a>'
    if parsed.menu_ends:
        link = f"<li>{link}</li>"
    indent = re.match(r"[ \t]*", content[content.rfind("\n", 0, position) + 1:position]).group()
    return content[:position] + f"{link}\n{indent}" + content[position:]


def blank_button_grid(request):
    count = _BLANK_BUTTONS.search(request)
    dimensions = _GRID_SIZE.search(request)
    if not (count and dimensions and re.search(r"пуст\w*|без\s+текста", request, re.I)
            and re.search(r"ничего не дела|без\s+действи|неактивн", request, re.I)):
        return None
    columns, rows = map(int, dimensions.groups())
    if 1 <= columns <= 20 and 1 <= rows <= 20 and columns * rows == int(count[1]):
        return columns, rows
    return None


def heading_match(request):
    return _HEADING.search(request)


def expand_button_grid(document, grid):
    columns, rows = grid
    button = '    <button type="button" disabled style="min-width:0; aspect-ratio:1"></button>'
    markup = (
        f'<div style="display:grid; grid-template-columns:repeat({columns}, minmax(0, 1fr)); '
        f'gap:0.25rem; width:min(100%, {columns * 2}rem)">\n'
        + "\n".join([button] * (columns * rows))
        + "\n  </div>"
    )
    return document.replace(BUTTON_GRID_MARKER, markup, 1)


def button_grid_page(heading, grid):
    title = html.escape(heading)
    document = (
        '<!doctype html>\n<html lang="ru">\n<head>\n'
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{title}</title>\n</head>\n<body>\n<main>\n"
        f"  <h1>{title}</h1>\n  {BUTTON_GRID_MARKER}\n"
        "</main>\n</body>\n</html>\n"
    )
    return expand_button_grid(document, grid)
