"""Narrow, file-preserving edits for explicit CSS selectors and HTML attributes."""

import html
import re
from dataclasses import dataclass

from .stylesheet_links import _Markup, connect_stylesheet, local_stylesheets, requested_link


_NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
_SELECTOR = re.compile(r"(?:(?P<tag>[a-zA-Z][\w-]*))?(?P<sigil>[#.])(?P<name>" + _NAME + r")")
_COLOR = re.compile(
    r"(?:(?:измен\w*|поменяй(?:те)?)\s+цвет(?:а)?|покрась(?:те)?)\s+"
    r"(?P<tag>кноп\w+|элемент\w+)\s+(?:с\s+)?(?P<attribute>id|class)\s*[=:]?\s*"
    r"(?P<names>[#.]?" + _NAME + r"(?:\s*(?:,|\bи\b)\s*[#.]?" + _NAME + r")*)"
    r"\s+(?:на|в)\s+(?P<color>#[0-9a-f]{3}(?:[0-9a-f]{3})?|[а-яё]+|blue|red|green|black|white)",
    re.I,
)
_ATTR = re.compile(
    r"(?:добавь(?:те)?|установи(?:те)?|назначь(?:те)?|присвой(?:те)?)\s+"
    r"(id|class)\s*[=:]?\s*[«\"']?(" + _NAME + r")[»\"']?"
    r"(?:\s+(?:элементу\s+)?([#.]" + _NAME + r")|\s+кнопке\s*№?\s*(\d{1,3}))?",
    re.I,
)
_PAGE_SUFFIX = re.compile(r"\s+(?:на странице|в)\s+([\w./-]+\.html?)$", re.I)
_ATTRIBUTE = re.compile(r'''(?P<name>[^\s=/<>]+)(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?''')


@dataclass(frozen=True)
class Edit:
    page: str
    stylesheet: str = ""
    selectors: tuple = ()
    color: str = ""
    attribute: str = ""
    value: str = ""
    selector: str = ""
    ordinal: int = 0


def parse(request, picked_selector="", picked_page=""):
    request = request.strip().rstrip(".!").strip()
    link = None
    parts = re.split(r"(?<=\.html)\.\s+|(?<=\.htm)\.\s+", request, maxsplit=1, flags=re.I)
    if len(parts) == 2:
        link = requested_link({"source_message": parts[0]})
        if not link:
            return None
        request = parts[1]
    page_suffix = _PAGE_SUFFIX.search(request)
    page = page_suffix[1] if page_suffix else picked_page or "index.html"
    if page_suffix:
        request = request[:page_suffix.start()]
    if color := _COLOR.fullmatch(request):
        chosen = re.split(r"\s*(?:,|\bи\b)\s*", color["names"])
        prefix = "#" if color["attribute"].lower() == "id" else "."
        if any(name.startswith(("#", ".")) and not name.startswith(prefix) for name in chosen):
            return None
        tag = "button" if color["tag"].lower().startswith("кноп") else ""
        selectors = tuple(dict.fromkeys(tag + prefix + name.lstrip("#.") for name in chosen))
        stylesheet, page = link or ("", page)
        return Edit(page, stylesheet, selectors, color["color"])
    if not link and (attr := _ATTR.fullmatch(request)):
        selector = attr[3] or picked_selector
        return Edit(page, attribute=attr[1].lower(), value=attr[2], selector=selector, ordinal=int(attr[4] or 0))
    return None


class _Elements(_Markup):
    def __init__(self, source):
        self.tags = []
        super().__init__(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs), self.position(), self.get_starttag_text()))
        super().handle_starttag(tag, attrs)


def _matches(tags, selector):
    match = _SELECTOR.fullmatch(selector)
    if not match:
        return []
    tag = (match["tag"] or "").lower()
    name = match["name"]
    return [
        item for item in tags if (not tag or tag == item[0]) and (
            (item[1].get("id") or "") == name if match["sigil"] == "#"
            else name in (item[1].get("class") or "").split()
        )
    ]


def apply(edit, files, color=""):
    page = edit.page
    if page not in files:
        raise ValueError(f"Страница {page} не найдена. Укажите файл страницы.")
    source = files[page]
    doc = _Elements(source)
    if edit.selectors:
        return _apply_color(edit, doc, files, color)
    if edit.ordinal:
        buttons = [item for item in doc.tags if item[0] == "button"]
        matches = buttons[edit.ordinal - 1:edit.ordinal]
    else:
        matches = _matches(doc.tags, edit.selector)
    if len(matches) != 1:
        raise ValueError("Укажите один элемент по существующему #id, уникальному .class или номеру кнопки на странице.")
    _, attrs, start, markup = matches[0]
    attribute = edit.attribute
    previous = attrs.get(attribute) or ""
    if attribute == "id" and previous != edit.value:
        if _matches(doc.tags, "#" + edit.value):
            raise ValueError(f"id «{edit.value}» уже используется на странице. Какой другой id назначить?")
        if previous:
            raise ValueError(f"У элемента уже есть id «{previous}». Уточните, нужно ли его заменить.")
    if edit.value in previous.split():
        return {}
    value = f"{previous} {edit.value}".strip() if attribute == "class" else edit.value
    assignment = f'{attribute}="{html.escape(value, quote=True)}"'
    name_end = re.match(r"<[^\s/>]+", markup).end()
    for token in _ATTRIBUTE.finditer(markup, name_end):
        if token["name"].casefold() == attribute:
            tag = markup[:token.start()] + assignment + markup[token.end():]
            break
    else:
        tag = markup[:name_end] + " " + assignment + markup[name_end:]
    return {page: source[:start] + tag + source[start + len(markup):]}


def _apply_color(edit, doc, files, color):
    page = edit.page
    for selector in edit.selectors:
        matches = _matches(doc.tags, selector)
        if not matches or ("#" in selector and len(matches) != 1):
            raise ValueError(f"Не удалось однозначно найти «{selector}» на {page}. Каким элементам нужно назначить этот идентификатор или класс?")
    if not color:
        raise ValueError(f"Укажите цвет «{edit.color}» в формате HEX или назовите стандартный цвет.")
    stylesheet = edit.stylesheet
    source = files[page]
    if not stylesheet:
        linked = local_stylesheets(doc, page, files)
        if len(linked) != 1:
            raise ValueError(f"Укажите файл CSS для {page}. В запросе можно также попросить подключить его к странице.")
        stylesheet = linked[0]
    if stylesheet not in files:
        raise ValueError(f"Файл {stylesheet} не найден. Укажите существующий файл CSS.")
    updated = connect_stylesheet(source, page, stylesheet, allow_existing=True) if edit.stylesheet else source
    rule = ", ".join(edit.selectors) + " {\n  background-color: " + color + ";\n}\n"
    css = files[stylesheet]
    changes = {stylesheet: css.rstrip() + ("\n\n" if css.strip() else "") + rule} if rule not in css else {}
    if updated != source:
        changes[page] = updated
    return changes
