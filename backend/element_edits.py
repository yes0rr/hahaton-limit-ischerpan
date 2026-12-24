"""Narrow, file-preserving edits for explicit CSS selectors and HTML attributes."""

import html
import posixpath
import re
from dataclasses import dataclass
from urllib.parse import quote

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
_ADD_BUTTONS = re.compile(
    r"добавь(?:те)?\s+(?:(?:ещ[её])\s+)?(\d{1,3})\s+кноп(?:ку|ки|ок)"
    r"(?:\s+(?:на странице|в)\s+([\w./-]+\.html?))?"
    r"(?:\s+с\s+id\s+([A-Za-z_][A-Za-z0-9_-]*?)(?:xx|хх)\s*"
    r"\(\s*вместо\s+(?:xx|хх)\s+числа\s+от\s+(\d{1,4})\s+до\s+(\d{1,4})\s*\))?"
    r"(?:\s+с\s+(?:текстом|надписью)\s+[«\"]([^»\"\n]{1,120})[»\"])?",
    re.I,
)
_ALL_BUTTONS_COLOR = re.compile(
    r"(?:измен\w*\s+цвет(?:а)?|поменяй(?:те)?\s+цвет|покрась(?:те)?)\s+"
    r"(?:всех\s+кнопок|все\s+кнопки)\s+(?:на|в)\s+"
    r"(#[0-9a-f]{3}(?:[0-9a-f]{3})?|[а-яё]+|blue|red|green|black|white)",
    re.I,
)
_ADD_TEXT_ELEMENT = re.compile(
    r"добавь(?:те)?\s+(?:нов(?:ый|ую)\s+)?(абзац|заголовок(?:\s+h[1-6])?|ссылку|кнопку)\s+"
    r"(?:с\s+текстом\s+)?[«\"]([^»\"\n]{1,600})[»\"]"
    r"(?:\s+на\s+([\w./-]+\.html?))?(?:\s+в\s+конец)?",
    re.I,
)
_TAGS = {"абзац": "p", "заголовок": "h2", "кнопку": "button", "ссылку": "a"}
_REPLACE_TEXT = re.compile(
    r"(?:замени(?:те)?|измени(?:те)?|поменяй(?:те)?)\s+"
    r"(?:(заголовок|текст\s+кнопки|текст\s+ссылки|текст)\s+)?"
    r"(?:[«\"]([^»\"\n]{1,400})[»\"]\s+)?на\s+[«\"]([^»\"\n]{1,400})[»\"]",
    re.I,
)
_TEXT_KINDS = {"заголовок": "heading", "текст кнопки": "button", "текст ссылки": "a", "текст": ""}
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_TEXT_SCOPE = _HEADINGS | {"button", "a", "footer", "script", "style", "textarea", "template"}
_FOOTER_YEAR = re.compile(
    r"(?:обнови(?:те)?|замени(?:те)?|поменяй(?:те)?)\s+год\s+(\d{4})\s+на\s+(\d{4})"
    r"\s+в\s+(?:подвале|футере)(\s+на\s+всех\s+страницах)?",
    re.I,
)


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
    button_count: int | None = None
    id_range: tuple = ()
    label: str = ""
    all_buttons: bool = False
    tag: str = ""
    destination: str = ""
    text_match: str | None = None
    footer_year: tuple = ()
    all_pages: bool = False

    @property
    def title(self):
        if self.footer_year:
            return "Обновление года в подвале"
        if self.button_count is not None:
            return f"Добавление кнопок в {self.page}"
        if self.text_match is not None:
            return f"Замена текста на {self.page}"
        if self.tag:
            return f"Добавление элемента в {self.page}"
        if self.all_buttons:
            return f"Цвет всех кнопок в {self.page}"
        if self.selectors:
            return f"Стили для {', '.join(self.selectors)}"
        return f"Назначение {self.attribute}={self.value}"


def parse(request, picked_selector="", picked_page=""):
    request = request.strip().rstrip(".!").strip()
    if buttons := _ADD_BUTTONS.fullmatch(request):
        ids = (buttons[3], int(buttons[4]), int(buttons[5])) if buttons[3] else ()
        return Edit(
            buttons[2] or picked_page or "index.html", button_count=int(buttons[1]),
            id_range=ids, label=buttons[6] or "",
        )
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
    if not link and (year := _FOOTER_YEAR.fullmatch(request)):
        return Edit(page, footer_year=(year[1], year[2]), all_pages=bool(year[3]))
    if not link and (replacement := _REPLACE_TEXT.fullmatch(request)):
        category = _TEXT_KINDS.get((replacement[1] or "").lower(), "")
        if replacement[2] or category:
            return Edit(page, tag=category, label=replacement[3], text_match=replacement[2] or "")
    if not link and (element := _ADD_TEXT_ELEMENT.fullmatch(request)):
        kind = element[1].lower()
        return Edit(page, tag=_TAGS.get(kind, kind.split()[-1]), label=element[2], destination=element[3] or "")
    if not link and (color := _ALL_BUTTONS_COLOR.fullmatch(request)):
        return Edit(page, color=color[1], all_buttons=True)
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
        self.source = source
        self.tags = []
        self.text_nodes = []
        self.text_scope = []
        self.button_ends = []
        self.body_end = None
        self.html_end = None
        super().__init__(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs), self.position(), self.get_starttag_text()))
        if tag in _TEXT_SCOPE:
            self.text_scope.append(tag)
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "button":
            self.button_ends.append(self.position())
        elif tag == "body":
            self.body_end = self.position()
        elif tag == "html":
            self.html_end = self.position()
        if self.text_scope and self.text_scope[-1] == tag:
            self.text_scope.pop()
        super().handle_endtag(tag)

    def handle_data(self, data):
        if not data.strip() or any(tag in {"script", "style", "textarea", "template"} for tag in self.text_scope):
            return
        start = self.position()
        end = self.source.find("<", start)
        end = len(self.source) if end < 0 else end
        if html.unescape(self.source[start:end]) == data:
            self.text_nodes.append((start, end, self.text_scope[-1] if self.text_scope else "", data.strip()))

    def content_end(self, source):
        return next((offset for offset in (self.body_end, self.html_end) if offset is not None), len(source))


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
    if edit.footer_year:
        pages = [name for name in files if name.lower().endswith((".html", ".htm"))] if edit.all_pages else [page]
        return replace_footer_year(files, *edit.footer_year, pages=pages)
    if page not in files:
        raise ValueError(f"Страница {page} не найдена. Укажите файл страницы.")
    source = files[page]
    doc = _Elements(source)
    if edit.button_count is not None:
        return {page: _add_buttons(edit, doc, source)}
    if edit.text_match is not None:
        return _replace_text(edit, doc, source)
    if edit.tag:
        return {page: _insert_text_element(edit, doc, files)}
    if edit.all_buttons:
        return _color_all_buttons(page, doc, source, color)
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
    tag = _set_attribute(markup, attribute, value)
    return {page: source[:start] + tag + source[start + len(markup):]}


def _set_attribute(markup, attribute, value):
    assignment = f'{attribute}="{html.escape(value, quote=True)}"'
    name_end = re.match(r"<[^\s/>]+", markup).end()
    for token in _ATTRIBUTE.finditer(markup, name_end):
        if token["name"].casefold() == attribute:
            return markup[:token.start()] + assignment + markup[token.end():]
    return markup[:name_end] + " " + assignment + markup[name_end:]


def _add_buttons(edit, doc, source):
    count = edit.button_count
    if not 1 <= count <= 100:
        raise ValueError("Укажите количество новых кнопок от 1 до 100 для одной правки.")
    names = []
    if edit.id_range:
        prefix, first, last = edit.id_range
        if last - first + 1 != count:
            raise ValueError("Количество кнопок не совпадает с диапазоном ID. Какой диапазон использовать?")
        names = [f"{prefix}{number}" for number in range(first, last + 1)]
        existing = {attrs.get("id") for _, attrs, _, _ in doc.tags}
        if conflicts := existing.intersection(names):
            raise ValueError(f"Эти id уже используются: {', '.join(sorted(conflicts))}. Укажите свободный диапазон.")
    starts = [(start, markup) for tag, _, start, markup in doc.tags if tag == "button"]
    label = edit.label
    position = doc.content_end(source)
    if starts:
        ends = doc.button_ends
        if len(ends) != len(starts) or any(start + len(markup) > end for (start, markup), end in zip(starts, ends)):
            raise ValueError("У существующих кнопок нарушена разметка. Укажите точное место вставки.")
        rendered_ends = [source.index(">", end) + 1 for end in ends]
        if any(source[end:start].strip() for end, (start, _) in zip(rendered_ends, starts[1:])):
            raise ValueError("На странице несколько групп кнопок. После какой группы добавить новые?")
        position = rendered_ends[-1]
        if not label:
            labels = {html.unescape(source[start + len(markup):end]).strip()
                      for (start, markup), end in zip(starts, ends)}
            if len(labels) != 1 or any("<" in item or ">" in item for item in labels):
                raise ValueError("У существующих кнопок разные подписи. Какой текст написать на новых?")
            label = labels.pop()
    else:
        label = label or "Кнопка"
    ids = [f' id="{name}"' for name in names] if names else [""] * count
    buttons = "\n".join(f'<button type="button"{item}>{html.escape(label)}</button>' for item in ids)
    return source[:position] + "\n" + buttons + "\n" + source[position:]


def _color_all_buttons(page, doc, source, color):
    if not color:
        raise ValueError("Укажите стандартный цвет или его HEX-код.")
    buttons = [
        item for item in doc.tags
        if item[0] == "button" or (item[0] == "input" and (item[1].get("type") or "").lower() in {"button", "submit", "reset"})
    ]
    if not buttons:
        raise ValueError(f"В HTML страницы {page} нет кнопок. Укажите, где формируются кнопки, которые нужно перекрасить.")
    declaration = f"background-color: {color};"
    updated = source
    for _, attrs, start, markup in reversed(buttons):
        previous = (attrs.get("style") or "").rstrip()
        if previous.endswith(declaration):
            continue
        separator = "" if not previous else (" " if previous.endswith(";") else "; ")
        tag = _set_attribute(markup, "style", previous + separator + declaration)
        updated = updated[:start] + tag + updated[start + len(markup):]
    return {page: updated} if updated != source else {}


def _insert_text_element(edit, doc, files):
    source = files[edit.page]
    label = html.escape(edit.label)
    if edit.tag == "a":
        if edit.destination not in files:
            raise ValueError("Укажите существующую страницу, на которую должна вести ссылка.")
        if doc.has_base:
            raise ValueError("У страницы настроен базовый URL. Укажите точный адрес ссылки.")
        href = quote(posixpath.relpath(edit.destination, posixpath.dirname(edit.page) or "."), safe="/.")
        markup = f'<a href="{href}">{label}</a>'
    elif edit.destination:
        raise ValueError("Для перехода на другую страницу попросите добавить ссылку.")
    elif edit.tag == "button":
        markup = f'<button type="button">{label}</button>'
    else:
        markup = f"<{edit.tag}>{label}</{edit.tag}>"
    position = doc.content_end(source)
    return source[:position] + "\n" + markup + "\n" + source[position:]


def _replace_text(edit, doc, source):
    tags = _HEADINGS if edit.tag == "heading" else {edit.tag}
    matches = [
        (start, end, text) for start, end, tag, text in doc.text_nodes
        if (not edit.tag or tag in tags) and (not edit.text_match or text == edit.text_match)
    ]
    if len(matches) != 1:
        raise ValueError(f"На {edit.page} не удалось выделить один фрагмент. Напишите его полный текущий текст.")
    start, end, old = matches[0]
    if old == edit.label:
        return {}
    raw = source[start:end]
    leading = raw[:len(raw) - len(raw.lstrip())]
    trailing = raw[len(raw.rstrip()):]
    return {edit.page: source[:start] + leading + html.escape(edit.label) + trailing + source[end:]}


def replace_footer_year(files, old, new, *, pages, copyright_only=False):
    changes = {}
    pattern = re.compile((r"(?<=© )" if copyright_only else "") + r"\b" + re.escape(old) + r"\b")
    for page in pages:
        if page not in files:
            raise ValueError(f"Страница {page} не найдена. Укажите файл страницы.")
        source = files[page]
        updated = source
        for start, end, tag, _ in reversed(_Elements(source).text_nodes):
            if tag == "footer":
                updated = updated[:start] + pattern.sub(new, source[start:end]) + updated[end:]
        if updated != source:
            changes[page] = updated
    return changes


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
