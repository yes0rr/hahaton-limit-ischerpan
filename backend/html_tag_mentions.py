"""Распознавание HTML-тегов, названных в запросе без угловых скобок («тегу h1», «в footer»).

Компактная qwen3:4b хорошо находит элемент, когда пользователь пишет «<h1>»,
и часто промахивается, когда тег назван просто «h1». Здесь мы находим такие
упоминания и передаём модели короткую подсказку с точными открывающими тегами
из целевого файла. Для простых правок одного тега (цвет текста, цвет фона,
замена текста) правка выполняется детерминированно, без модели.
"""

import html
import re

from .element_edits import normalize_color

# Теги, для которых достаточно границы слова.
WORD_TAGS = frozenset(
    "h1 h2 h3 h4 h5 h6 header footer nav main aside section article button form input "
    "textarea select label img table thead tbody tr td th ul ol li div span body title "
    "figure figcaption".split()
)
# Однобуквенные теги считаем тегом только после слова «тег»/«элемент».
CONTEXT_TAGS = frozenset({"p", "a"})
ALL_TAGS = WORD_TAGS | CONTEXT_TAGS

_TAG_ALT = "|".join(sorted(ALL_TAGS, key=len, reverse=True))
_BRACKET_RE = re.compile(
    r"(?:<|&lt;)\s*/?\s*(" + _TAG_ALT + r")\b[^<>]{0,200}?(?:>|&gt;)",
    re.I,
)
_WORD_RE = re.compile(r"(?<![\w.#/\\-])(" + "|".join(sorted(WORD_TAGS, key=len, reverse=True)) + r")(?![\w-])", re.I)
_CONTEXT_RE = re.compile(
    r"\b(?:тег|тэги|теги|элемент)\w*\s+[«\"'\x60]?(?:<|&lt;)?\s*([pa])\s*(?:>|&gt;)?[»\"'\x60]?(?![\w-])",
    re.I,
)
_FILE_AFTER_RE = re.compile(r"^\.(?:html?|css|js|json|png|jpe?g|svg|webp)\b", re.I)


def mentioned_tags(text):
    """HTML-теги, упомянутые в тексте запроса, в порядке появления, без повторов."""
    raw = str(text or "")
    found = []
    for regex in (_BRACKET_RE, _WORD_RE, _CONTEXT_RE):
        for match in regex.finditer(raw):
            tag = match.group(1).lower()
            if regex is _WORD_RE and _FILE_AFTER_RE.match(raw[match.end():]):
                continue
            found.append((match.start(), tag))
    result = []
    for _, tag in sorted(found):
        if tag not in result:
            result.append(tag)
    return result[:4]


def _opening_tags(content, tag):
    pattern = re.compile(r"<" + re.escape(tag) + r"(?=[\s/>])[^>]*>", re.I)
    return list(pattern.finditer(content))


def tag_hint(request_text, files):
    """Компактная подсказка: упомянутые теги и их точные открывающие теги в целевых файлах."""
    tags = mentioned_tags(request_text)
    if not tags:
        return []
    hints = []
    for tag in tags:
        occurrences = []
        for name, content in files.items():
            if not str(name).lower().endswith((".html", ".htm")) or not isinstance(content, str):
                continue
            matches = _opening_tags(content, tag)
            for match in matches[:3]:
                line_no = content.count("\n", 0, match.start()) + 1
                line = content.splitlines()[line_no - 1].strip() if content.splitlines() else ""
                item = {"file": name, "open": match.group(0)[:140], "line": line_no}
                if len(line) <= 200:
                    item["text"] = line
                occurrences.append(item)
            if len(matches) > 3:
                occurrences.append({"file": name, "more": len(matches) - 3})
        hints.append({"tag": tag, "means": f"<{tag}>", "found": occurrences[:4] or "нет в целевых файлах"})
    return hints


HINT_INSTRUCTION = (
    " html_tags — HTML-теги, названные в запросе (в том числе без угловых скобок: «h1» означает тег <h1>), "
    "и их точные открывающие теги из файла. Бери old из этих фрагментов дословно."
)


# ---------------------------------------------------------------------------
# Детерминированные простые правки одного тега
# ---------------------------------------------------------------------------

_PAGE_RE = re.compile(r"\b([\w./-]+\.html?)\b", re.I)
_COMPLEX_RE = re.compile(
    r"добав|удал|убер|встав|перенес|перемест|скрой|скрипт|javascript|все\s+страниц|кажд\w*\s+страниц|"
    r"ссылк\w*\s+на|картинк|изображен|шрифт|размер|класс|\bid\b|отступ|выравн",
    re.I,
)
_QUOTED_PAIR_RE = re.compile(r"[«\"]([^«»\"\n]{1,200})[»\"]\s+на\s+[«\"]([^«»\"\n]{1,200})[»\"]")
_TEXT_TO_RE = re.compile(
    r"(?:текст|заголов\w*|надпис\w*|содержим\w*)[^«\"\n]{0,80}?\bна\s+[«\"]([^«»\"\n]{1,200})[»\"]",
    re.I,
)


def _requested_color(text, kind):
    """kind: 'text' или 'background'. Возвращает CSS-цвет или ''."""
    if kind == "background":
        anchor = re.compile(r"(?:цвет\w*\s+фона|фон\w*|background(?:-color)?)", re.I)
    else:
        anchor = re.compile(r"цвет\w*\s+(?:текста|шрифта|букв)\w*|цвет\w*", re.I)
    token_re = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|[a-zA-Zа-яёА-ЯЁ][\w-]*")
    for match in anchor.finditer(text):
        tail = text[match.end():match.end() + 80].split("\n", 1)[0]
        for token in token_re.finditer(tail):
            word = token.group(0)
            low = word.lower()
            if kind == "text" and low.startswith("фон"):
                break
            if kind == "background" and low.startswith(("текст", "шрифт", "букв")):
                break
            if low in ALL_TAGS or low in {"на", "в", "цвет", "цвета", "тег", "тега", "тегу", "теге"}:
                continue
            if word.startswith("#"):
                return low
            color = normalize_color(word)
            if color:
                return color
            # Первое значимое слово после указания цвета не является цветом — не угадываем.
            if low not in {"сделай", "сделайте", "поменяй", "измени", "для"}:
                break
    return ""


def _set_style(open_tag, prop, value):
    style_re = re.compile(r"(\sstyle\s*=\s*)(['\"])(.*?)\2", re.I | re.S)
    decl = f"{prop}: {value}"
    match = style_re.search(open_tag)
    if not match:
        stripped = open_tag[:-1].rstrip()
        closing = ">"
        if stripped.endswith("/"):
            stripped = stripped[:-1].rstrip()
            closing = " />"
        return stripped + f' style="{decl}"' + closing
    body = match.group(3)
    prop_re = re.compile(r"(^|;)\s*" + re.escape(prop) + r"\s*:[^;]*", re.I)
    if prop_re.search(body):
        body = prop_re.sub(lambda m: (m.group(1) + " " if m.group(1) else "") + decl, body, count=1)
    else:
        body = body.strip()
        if body and not body.endswith(";"):
            body += ";"
        body = (body + " " if body else "") + decl + ";"
    quote = match.group(2)
    return open_tag[:match.start()] + match.group(1) + quote + body + quote + open_tag[match.end():]


def simple_tag_edit(task, workspace_files):
    """Простая правка одного явно названного тега. Возвращает (files, summary) или None."""
    source = str(task.get("source_message") or "")
    change = str(task.get("change") or "")
    if source.lstrip().startswith("Конструктор сайтов:") or "Элемент:" in source:
        return None
    request = source if not change or change.strip() == source.strip() else source + "\n" + change
    if _COMPLEX_RE.search(request):
        return None
    tags = mentioned_tags(request)
    if len(tags) != 1:
        return None
    tag = tags[0]

    text_color = _requested_color(request, "text")
    bg_color = _requested_color(request, "background")
    new_text = ""
    pair = _QUOTED_PAIR_RE.search(request)
    old_text = ""
    if pair and re.search(r"текст|заголов|надпис|замен|поменя|измен", request, re.I):
        old_text, new_text = pair.group(1), pair.group(2)
    elif not pair:
        m_text = _TEXT_TO_RE.search(request)
        if m_text:
            new_text = m_text.group(1)
    if not (text_color or bg_color or new_text):
        return None
    if new_text and re.search(r"[<>]", new_text):
        return None

    targets = [name for name in (task.get("files") or []) if name in workspace_files]
    pages = [name for name in targets if name.lower().endswith((".html", ".htm"))]
    named = [p for p in _PAGE_RE.findall(request) if p in workspace_files]
    if named:
        pages = [p for p in pages if p in named] or []
    if len(pages) != 1:
        return None
    page = pages[0]
    content = workspace_files[page].replace("\r\n", "\n")
    matches = _opening_tags(content, tag)
    if len(matches) != 1:
        return None
    match = matches[0]
    open_tag = match.group(0)
    updated = content
    done = []

    if new_text:
        if tag in {"img", "input", "br", "hr"}:
            return None
        close = re.compile(r"</\s*" + re.escape(tag) + r"\s*>", re.I).search(content, match.end())
        if not close:
            return None
        inner = content[match.end():close.start()]
        if "<" in inner:
            return None
        current = html.unescape(inner).strip()
        if old_text and current != old_text.strip():
            return None
        lead = inner[:len(inner) - len(inner.lstrip())]
        trail = inner[len(inner.rstrip()):]
        updated = content[:match.end()] + lead + html.escape(new_text, quote=False) + trail + content[close.start():]
        done.append(f"текст <{tag}> заменён на «{new_text}»")

    if text_color or bg_color:
        new_open = open_tag
        if text_color:
            new_open = _set_style(new_open, "color", text_color)
            done.append(f"цвет текста <{tag}> {text_color}")
        if bg_color:
            new_open = _set_style(new_open, "background-color", bg_color)
            done.append(f"цвет фона <{tag}> {bg_color}")
        if new_open != open_tag:
            updated = updated.replace(open_tag, new_open, 1) if not new_text else _replace_open_after_text(updated, tag, new_open)
    if updated == content:
        return None
    return {page: updated}, "По названному тегу: " + ", ".join(done) + "."


def _replace_open_after_text(content, tag, new_open):
    matches = _opening_tags(content, tag)
    if len(matches) != 1:
        return content
    m = matches[0]
    return content[:m.start()] + new_open + content[m.end():]
