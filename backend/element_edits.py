"""Narrow, file-preserving edits for explicit CSS selectors and HTML attributes."""

import html
import posixpath
import re
from dataclasses import dataclass
from urllib.parse import quote

from .stylesheet_links import _Markup, connect_stylesheet, requested_link


_NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
_SELECTOR = re.compile(r"(?:(?P<tag>[a-zA-Z][\w-]*))?(?P<sigil>[#.])(?P<name>" + _NAME + r")")
_COLOR = re.compile(
    r"(?:(?:измен\w*|поменяй(?:те)?|замени(?:те)?)\s+(?P<property>цвет(?:а)?(?:\s+(?:текста|фона))?|фон)"
    r"|покрась(?:те)?|перекрась(?:те)?)\s+"
    r"(?P<tag>кноп\w+|элемент\w+)\s+(?:с\s+)?(?P<attribute>id|class|классом|идентификатором)\s*[=:]?\s*"
    r"(?P<names>[#.]?" + _NAME + r"(?:\s*(?:,|\bи\b)\s*[#.]?" + _NAME + r")*)"
    r"\s+(?:на|в)\s+(?P<color>#[0-9a-f]{6}|#[0-9a-f]{3}|(?:(?:т[её]мно|светло)[ -])?[a-zа-яё]+)",
    re.I,
)
_ATTR = re.compile(
    r"(?:добавь(?:те)?|установи(?:те)?|назначь(?:те)?|присвой(?:те)?)\s+"
    r"(id|class)\s*[=:]?\s*[«\"']?(" + _NAME + r")[»\"']?"
    r"(?:\s+(?:элементу\s+)?([#.]" + _NAME + r")|\s+кнопке\s*№?\s*(\d{1,3}))?",
    re.I,
)
_PAGE_TOKEN = r'[«"\x60]?([\w./-]+\.html?)[»"\x60]?'
_PAGE_SUFFIX = re.compile(r"\s+(?:на странице|в)\s+" + _PAGE_TOKEN + "$", re.I)
_PAGE_PREFIX = re.compile(r"^(?:на странице|в)\s+" + _PAGE_TOKEN + r"\s*,?\s+", re.I)
_ATTRIBUTE = re.compile(r'''(?P<name>[^\s=/<>]+)(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?''')
_ADD_BUTTONS = re.compile(
    r"добавь(?:те)?\s+(?:(?:ещ[её])\s+)?(\d{1,3})\s+кноп(?:ку|ки|ок)"
    r"(?:\s+(?:на странице|в)\s+([\w./-]+\.html?))?"
    r"(?:\s+с\s+id\s+([A-Za-z_][A-Za-z0-9_-]*?)(?:xx|хх)\s*"
    r"\(\s*вместо\s+(?:xx|хх)\s+числа\s+от\s+(\d{1,4})\s+до\s+(\d{1,4})\s*\))?"
    r"(?:\s+с\s+(?:текстом|надписью)\s+[«\"]([^»\"\n]{1,120})[»\"])?",
    re.I,
)
_BUTTON_COLOR = re.compile(
    r'(?:пожалуйста,\s*)?(?P<verb>'
    r'(?:измени(?:те)?|поменяй(?:те)?|замени(?:те)?)\s+(?P<property>цвет(?:а)?(?:\s+(?:текста|фона))?|фон)'
    r'|покрась(?:те)?|перекрась(?:те)?|сделай(?:те)?)\s+'
    r'(?P<target>(?:(?:всех|все|эту|этой)\s+)?(?:кнопки|кнопку|кнопок))'
    r'(?:\s+(?:на\s+главной(?:\s+странице)?|на\s+странице\s+[«"\x60]?(?P<mid_page>[\w./-]+\.html?)[»"\x60]?))?'
    r'(?:\s+(?:с\s+текстом\s+)?[«"](?P<label>[^»"\n]{1,120})[»"]'
    r'|\s+(?P<plain_label>[^.!?,«»"\n]{1,90}?)(?=\s+(?:на|в)\s+))?,?\s*'
    r'(?:(?:(?:на|в)\s+)?(?P<color>#[0-9a-f]{6}|#[0-9a-f]{3}|(?:(?:т[её]мно|светло)[ -])?[a-zа-яё]+))?'
    r'(?:\s*(?:,|и)?\s*с\s+(?P<text_color>#[0-9a-f]{6}|#[0-9a-f]{3}|(?:(?:т[её]мно|светло)[ -])?[a-zа-яё]+)\s+текст\w*)?',
    re.I,
)
_DIRECT_COLOR = re.compile(
    r'(?:покрась(?:те)?|перекрась(?:те)?|(?:поменяй|измени)\s+(?:цвет|фон))\s+'
    r'(?P<selector>(?:[a-zA-Z][\w-]*)?[.#]' + _NAME + r')'
    r'\s+(?:на|в)\s+(?P<color>#[0-9a-f]{6}|#[0-9a-f]{3}|(?:(?:т[её]мно|светло)[ -])?[a-zа-яё]+)',
    re.I,
)
_EVERY_PAGE = re.compile(r"\s+на\s+всех\s+страницах(?:\s+сайта)?$", re.I)
_COLOR_ALIASES = {
    # Preserve the palette used by existing Russian commands.
    "красн": "#dc2626", "син": "#2563eb", "зелён": "#16a34a", "зелен": "#16a34a",
    "бел": "#ffffff", "чёрн": "#111827", "черн": "#111827",
    "жёлт": "#eab308", "желт": "#eab308", "фиолетов": "#7c3aed",
    "оранжев": "#ea580c", "сер": "#64748b", "розов": "#db2777",
    "голуб": "#0284c7", "бирюзов": "#0d9488", "бордов": "#991b1b", "ал": "#dc2626",
    "тёмно-син": "#1e3a8a", "темно-син": "#1e3a8a",
    "светло-син": "#93c5fd", "тёмно-зелён": "#166534", "темно-зелен": "#166534",
    "тёмно-зелен": "#166534", "темно-зелён": "#166534",
    "светло-зелен": "#86efac", "светло-зелён": "#86efac",
}
_NAMED_COLORS = frozenset("blue red green white black yellow orange purple gray grey pink cyan navy teal brown lime gold violet".split())


def normalize_color(value):
    value = value.strip().casefold().replace(" ", "-")
    if value in _NAMED_COLORS or re.fullmatch(r"#[a-f0-9]{3}(?:[a-f0-9]{3})?", value):
        return value
    stem = re.sub(r"(?:ыми|ими|ого|ему|ому|ую|юю|ый|ий|ая|яя|ое|ее|ые|ие|ым|им|ой|ей)$", "", value)
    return _COLOR_ALIASES.get(stem, "")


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
    tag: str = ""
    destination: str = ""
    text_match: str | None = None
    footer_year: tuple = ()
    all_pages: bool = False
    button_color: bool = False
    color_property: str = "background-color"
    text_color: str = ""
    single_button: bool = False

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
        if self.button_color:
            if self.all_pages:
                return "Цвет кнопок на всех страницах"
            return f"Цвет кнопок на {self.page}"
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
    elif page_prefix := _PAGE_PREFIX.search(request):
        page = page_prefix[1]
        request = request[page_prefix.end():]
    if not link and (year := _FOOTER_YEAR.fullmatch(request)):
        return Edit(page, footer_year=(year[1], year[2]), all_pages=bool(year[3]))
    if not link and (replacement := _REPLACE_TEXT.fullmatch(request)):
        category = _TEXT_KINDS.get((replacement[1] or "").lower(), "")
        if replacement[2] or category:
            return Edit(page, tag=category, label=replacement[3], text_match=replacement[2] or "")
    if not link and (element := _ADD_TEXT_ELEMENT.fullmatch(request)):
        kind = element[1].lower()
        return Edit(page, tag=_TAGS.get(kind, kind.split()[-1]), label=element[2], destination=element[3] or "")
    if color := _COLOR.fullmatch(request):
        chosen = re.split(r"\s*(?:,|\bи\b)\s*", color["names"])
        prefix = "#" if color["attribute"].lower() in {"id", "идентификатором"} else "."
        if any(name.startswith(("#", ".")) and not name.startswith(prefix) for name in chosen):
            return None
        tag = "button" if color["tag"].lower().startswith("кноп") else ""
        selectors = tuple(dict.fromkeys(tag + prefix + name.lstrip("#.") for name in chosen))
        stylesheet, page = link or ("", page)
        property_name = "color" if "текста" in (color["property"] or "").casefold() else "background-color"
        return Edit(page, stylesheet, selectors, color["color"], color_property=property_name)
    every_page = _EVERY_PAGE.search(request)
    color_request = request[:every_page.start()] if every_page else request
    if not link and (color := _BUTTON_COLOR.fullmatch(color_request)):
        verb_low = (color["verb"] or "").casefold()
        raw_color = color["color"] or ""
        raw_text_color = color["text_color"] or ""
        # Фразы вроде «Сделайте кнопку заметнее» не относятся к быстрой смене цвета —
        # не угадываем index.html, даём обычному уточнителю (T2) задать все вопросы.
        if verb_low.startswith("сделай") and not normalize_color(raw_color):
            return None
        if raw_text_color and not normalize_color(raw_text_color):
            return None
        resolved_page = page
        if color["mid_page"]:
            resolved_page = color["mid_page"]
        elif re.search(r"\bна\s+главной(?:\s+странице)?\b", color_request, re.I):
            resolved_page = "index.html"
        target = color["target"].casefold()
        singular = target.split()[-1] == "кнопку" or target.startswith("эт")
        singular = singular or (target == "кнопки" and color["property"] is not None)
        label = (color["label"] or color["plain_label"] or "").strip()
        selection = picked_selector if not every_page and not label and not target.startswith(("все ", "всех ")) else ""
        if selection and not _SELECTOR.fullmatch(selection):
            return None
        return Edit(
            resolved_page, color=raw_color, button_color=True,
            selector=selection, label=label, single_button=singular or bool(label or selection),
            color_property="color" if "текста" in (color["property"] or "").casefold() else "background-color",
            text_color=normalize_color(raw_text_color) if raw_text_color else "",
            all_pages=bool(every_page),
        )
    if direct := _DIRECT_COLOR.fullmatch(request):
        stylesheet, page = link or ("", page)
        return Edit(page, stylesheet, (direct["selector"],), direct["color"])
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
        self.button_labels = {}
        self.button_label_stack = []
        self.body_end = None
        self.html_end = None
        super().__init__(source)

    def handle_starttag(self, tag, attrs):
        item = (tag, dict(attrs), self.position(), self.get_starttag_text())
        self.tags.append(item)
        if _is_button(item):
            self.button_labels[item[2]] = item[1].get("value") or item[1].get("aria-label") or ""
            if tag != "input":
                self.button_label_stack.append((tag, item[2], []))
        if tag in _TEXT_SCOPE:
            self.text_scope.append(tag)
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.button_label_stack and self.button_label_stack[-1][0] == tag:
            _, position, fragments = self.button_label_stack.pop()
            self.button_labels[position] = "".join(fragments).strip() or self.button_labels[position]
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
        if self.button_label_stack and not any(tag in {"script", "style", "template"} for tag in self.text_scope):
            self.button_label_stack[-1][2].append(data)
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
    if edit.button_color and edit.all_pages:
        pages = [name for name in files if name.lower().endswith((".html", ".htm"))]
        if edit.single_button:
            raise ValueError("Укажите одну страницу или попросите изменить все кнопки на всех страницах.")
        changes = {}
        matched = False
        for name in pages:
            doc = _Elements(files[name])
            if doc.button_labels or _script_button_template(doc, name, files):
                matched = True
                changes.update(_style_buttons(edit, name, doc, files[name], color, files))
        if not matched:
            raise ValueError("В HTML сайта не найдены кнопки. Укажите, где они формируются.")
        return changes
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
    if edit.button_color:
        return _style_buttons(edit, page, doc, source, color, files)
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


def _is_button(item):
    tag, attrs, _, _ = item
    classes = (attrs.get("class") or "").split()
    return (
        tag == "button"
        or tag == "input" and (attrs.get("type") or "").lower() in {"button", "submit", "reset"}
        or tag == "a" and (any(re.fullmatch(r"(?:btn|button)(?:[-_][\w-]+)?", name, re.I) for name in classes))
        or (attrs.get("role") or "").lower() == "button"
    )


def _button_label(text):
    return " ".join(text.casefold().split())


def _script_button_template(doc, page, files):
    scripts = re.findall(r"<script\b[^>]*>([\s\S]*?)</script\s*>", doc.source, re.I)
    for tag, attrs, _, _ in doc.tags:
        src = attrs.get("src") if tag == "script" else None
        if src and not src.startswith("/") and ":" not in src:
            path = posixpath.normpath(posixpath.join(posixpath.dirname(page), src.split("?")[0]))
            scripts.append(files.get(path, ""))
    return any(re.search(
        r"<button\b|<a\b[^>\n]{0,160}\bclass\s*=\s*['\"](?:button|btn)\b", script, re.I
    ) for script in scripts)


def _style_buttons(edit, page, doc, source, color, files):
    if not color:
        raise ValueError("Какой цвет нужен? Напишите его название или HEX-код, например #2563eb.")
    buttons = [item for item in doc.tags if item[2] in doc.button_labels]
    if edit.selector:
        buttons = _matches(buttons, edit.selector)
    elif edit.label:
        label = _button_label(edit.label)
        buttons = [item for item in buttons if _button_label(doc.button_labels[item[2]]) == label]
    script_buttons = not edit.single_button and _script_button_template(doc, page, files)
    if not buttons and not script_buttons:
        raise ValueError(f"На {page} не найдены подходящие кнопки. Укажите подпись, ID или место, где они формируются.")
    if edit.single_button and len(buttons) != 1:
        raise ValueError(f"На {page} найдено несколько подходящих кнопок. Укажите точную подпись или уникальный ID.")
    updated = _set_inline_color(source, buttons, edit.color_property, color)
    if edit.text_color and edit.color_property != "color":
        doc_after_bg = _Elements(updated)
        buttons_after = [item for item in doc_after_bg.tags if item[2] in doc_after_bg.button_labels]
        if edit.selector:
            buttons_after = _matches(buttons_after, edit.selector)
        elif edit.label:
            lbl = _button_label(edit.label)
            buttons_after = [item for item in buttons_after if _button_label(doc_after_bg.button_labels[item[2]]) == lbl]
        updated = _set_inline_color(updated, buttons_after, "color", edit.text_color)
    if script_buttons:
        extra_decl = f" color: {edit.text_color};" if (edit.text_color and edit.color_property != "color") else ""
        rule = f'<style data-site4site-button-style="{edit.color_property}">\n'
        rule += (
            f'button, input[type="button"], input[type="submit"], input[type="reset"], '
            f'a.button, a.btn, [role="button"] {{ {edit.color_property}: {color};{extra_decl} }}\n</style>'
        )
        marker = re.compile(r'<style data-site4site-button-style="' + edit.color_property + r'">[^<]*</style>')
        if marker.search(updated):
            updated = marker.sub(rule, updated, count=1)
        else:
            at = _Markup(updated).head_close
            if at is None:
                raise ValueError(f"В {page} нужен раздел head, чтобы стилизовать генерируемые кнопки.")
            updated = updated[:at] + rule + "\n" + updated[at:]
    return {page: updated} if updated != source else {}


def _set_inline_color(source, elements, property_name, color):
    updated = source
    for _, attrs, start, markup in sorted(elements, key=lambda item: item[2], reverse=True):
        previous = (attrs.get("style") or "").rstrip()
        # A previous inline !important would otherwise win over the new declaration.
        properties = "background(?:-color)?" if property_name == "background-color" else "color"
        important = " !important" if re.search(
            rf"(?:^|;)\s*(?:{properties})\s*:[^;]*!\s*important\b", previous, re.I
        ) else ""
        declaration = f"{property_name}: {color}{important};"
        if previous.endswith(declaration):
            continue
        separator = "" if not previous else (" " if previous.endswith(";") else "; ")
        tag = _set_attribute(markup, "style", previous + separator + declaration)
        updated = updated[:start] + tag + updated[start + len(markup):]
    return updated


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
    selected = {}
    for selector in edit.selectors:
        matches = _matches(doc.tags, selector)
        if selector.startswith("button") and not matches:
            matches = _matches([item for item in doc.tags if _is_button(item)], selector[len("button"):])
        if not matches or ("#" in selector and len(matches) != 1):
            raise ValueError(f"Не удалось однозначно найти «{selector}» на {page}. Каким элементам нужно назначить этот идентификатор или класс?")
        selected.update((item[2], item) for item in matches)
    if not color:
        raise ValueError(f"Укажите цвет «{edit.color}» в формате HEX или назовите стандартный цвет.")
    stylesheet = edit.stylesheet
    source = files[page]
    if not stylesheet:
        updated = _set_inline_color(source, selected.values(), edit.color_property, color)
        return {page: updated} if updated != source else {}
    if stylesheet not in files:
        raise ValueError(f"Файл {stylesheet} не найден. Укажите существующий файл CSS.")
    updated = connect_stylesheet(source, page, stylesheet, allow_existing=True) if edit.stylesheet else source
    rule_selectors = []
    for selector in edit.selectors:
        if selector.startswith("button") and not _matches(doc.tags, selector):
            button_targets = _matches([item for item in selected.values() if _is_button(item)], selector[len("button"):])
            rule_selectors.extend(item[0] + selector[len("button"):] for item in button_targets)
        else:
            rule_selectors.append(selector)
    rule = ", ".join(dict.fromkeys(rule_selectors)) + f" {{\n  {edit.color_property}: {color};\n}}\n"
    css = files[stylesheet]
    changes = {stylesheet: css.rstrip() + ("\n\n" if css.strip() else "") + rule} if not css.rstrip().endswith(rule.rstrip()) else {}
    if updated != source:
        changes[page] = updated
    return changes
