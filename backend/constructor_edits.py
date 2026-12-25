"""Детерминированное применение правок, отправленных из визуального конструктора.

Конструктор формирует сообщение вида:

    Конструктор сайтов: правки на странице index.html.
    Список изменений:
    1. [aside > h2] Изменён текст (было: "A" -> стало: "B")
    2. [aside > h2] Цвет фона -> #e050a7 (было: "rgb(255, 255, 255)" -> стало: "#e050a7")

Повторные правки одного свойства одного элемента склеиваются в одну итоговую
(первое «было» -> последнее «стало»), после чего текстовые и стилевые правки
применяются напрямую к элементу по CSS-селектору, без обращения к модели.
"""

import html
import re
from html.parser import HTMLParser

PREFIX = "Конструктор сайтов:"
_PAGE = re.compile(r"^Конструктор сайтов:\s*правки на странице\s+([\w./-]+\.html?)\s*\.", re.I)
_LINE = re.compile(r"^(\d+)\.\s*\[")
_PAIR = re.compile(r'\(было: "(.*)" -> стало: "(.*)"\)\s*$', re.S)
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_PART = re.compile(
    r"^(?P<tag>[a-zA-Z][\w-]*)?"
    r"(?P<rest>(?:#[\w-]+|\.[\w-]+|\[data-nm-block=(?:\"[^\"\\]*\"|'[^'\\]*')\]|:nth-of-type\(\d+\))*)"
    r"(?P<pseudo>:[\w-]+(?:\([^)]*\))?)*$"
)
_TOKENS = re.compile(r"#[\w-]+|\.[\w-]+|\[data-nm-block=(?:\"[^\"]*\"|'[^']*')\]|:nth-of-type\(\d+\)")
_SAFE_VALUE = re.compile(r"^[#\w\s.,%()+/-]{1,80}$")
_STRUCTURAL = re.compile(r"удал|продублир|Добавлен|Перетащен|Перемещ", re.I)


def is_constructor_message(message):
    return str(message or "").lstrip().startswith(PREFIX)


def _split_selector(line):
    """(selector, rest) для строки 'N. [selector] rest', учитывая вложенные скобки."""
    m = _LINE.match(line)
    if not m:
        return None
    i = m.end() - 1
    depth = 0
    quote = ""
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return line[m.end():i], line[i + 1:].strip()
        i += 1
    return None


def _kind(summary):
    if summary == "Изменён текст":
        return "text"
    if summary.startswith("Цвет фона"):
        return "bg"
    if summary.startswith("Цвет текста"):
        return "color"
    if summary.startswith("Размер шрифта"):
        return "font"
    return "other"


def parse_changes(message):
    """Список правок или None, если это не сообщение конструктора."""
    text = str(message or "").strip()
    if not is_constructor_message(text):
        return None
    changes = []
    for raw in text.splitlines()[1:]:
        line = raw.strip()
        if not line or line == "Список изменений:":
            continue
        parsed = _split_selector(line)
        if not parsed:
            changes.append({"selector": "", "kind": "other", "summary": line, "before": "", "after": ""})
            continue
        selector, rest = parsed
        pair = _PAIR.search(rest)
        before = after = ""
        summary = rest
        if pair:
            before, after = pair.group(1), pair.group(2)
            summary = rest[:pair.start()].strip()
        else:
            tail = re.search(r"\((.*)\)\s*$", rest)
            if tail:
                after = tail.group(1)
                summary = rest[:tail.start()].strip()
        changes.append({
            "selector": selector.strip(), "kind": _kind(summary), "summary": summary,
            "before": before, "after": after,
        })
    return changes


def coalesce(changes):
    """Склеивает повторные правки одного свойства одного элемента: первое «было» -> последнее «стало»."""
    out = []
    open_idx = {}
    for change in changes or []:
        kind = change.get("kind")
        selector = change.get("selector")
        if kind == "other":
            if _STRUCTURAL.search(change.get("summary", "")):
                for key in [k for k in open_idx if k[0] == selector]:
                    open_idx.pop(key, None)
            out.append(dict(change))
            continue
        key = (selector, kind)
        if key in open_idx:
            idx = open_idx[key]
            merged = dict(out[idx])
            merged["after"] = change.get("after", "")
            merged["summary"] = change.get("summary", merged["summary"])
            if merged["after"] == merged["before"]:
                out.pop(idx)
                open_idx.pop(key, None)
                for k, v in list(open_idx.items()):
                    if v > idx:
                        open_idx[k] = v - 1
            else:
                out[idx] = merged
            continue
        open_idx[key] = len(out)
        out.append(dict(change))
    return out


def collapse_message(message):
    """Текст сообщения конструктора со склеенными повторными правками (для модели)."""
    text = str(message or "")
    changes = parse_changes(text)
    if not changes:
        return text
    merged = coalesce(changes)
    if len(merged) == len(changes):
        return text
    lines = [text.strip().splitlines()[0], "Список изменений:"]
    for i, c in enumerate(merged, 1):
        row = f"{i}. [{c['selector']}] {c['summary']}"
        if c["before"] and c["after"]:
            row += f' (было: "{c["before"]}" -> стало: "{c["after"]}")'
        elif c["after"]:
            row += f" ({c['after']})"
        lines.append(row)
    return "\n".join(lines)


def page_of(message):
    m = _PAGE.match(str(message or "").strip())
    return m.group(1) if m else ""


class _Tree(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.line_starts = [0]
        for m in re.finditer("\n", source):
            self.line_starts.append(m.end())
        self.nodes = []
        self.stack = []
        self.feed(source)
        self.close()

    def _offset(self):
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._offset()
        raw = self.get_starttag_text() or ""
        parent = self.stack[-1] if self.stack else None
        node = {
            "tag": tag, "attrs": {k: (v if v is not None else "") for k, v in attrs},
            "start": start, "open_end": start + len(raw), "close_start": None,
            "parent": parent, "children": [], "index": len(self.nodes),
        }
        if parent is not None:
            self.nodes[parent]["children"].append(node["index"])
        self.nodes.append(node)
        if tag not in _VOID and not raw.endswith("/>"):
            self.stack.append(node["index"])
        else:
            node["close_start"] = node["open_end"]

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.nodes[self.stack[-1]]["tag"] == tag and self.nodes[self.stack[-1]]["close_start"] is None:
            self.stack.pop()

    def handle_endtag(self, tag):
        for depth in range(len(self.stack) - 1, -1, -1):
            if self.nodes[self.stack[depth]]["tag"] == tag:
                idx = self.stack[depth]
                self.nodes[idx]["close_start"] = self._offset()
                del self.stack[depth:]
                return


def _parse_part(part):
    m = _PART.match(part)
    if not m or m.group("pseudo"):
        return None
    spec = {"tag": (m.group("tag") or "").lower(), "id": None, "classes": [], "block": None, "nth": None}
    for token in _TOKENS.findall(m.group("rest") or ""):
        if token.startswith("#"):
            spec["id"] = token[1:]
        elif token.startswith("."):
            spec["classes"].append(token[1:])
        elif token.startswith("["):
            spec["block"] = token[len("[data-nm-block="):-1].strip("\"'")
        else:
            spec["nth"] = int(re.search(r"\d+", token).group())
    if not (spec["tag"] or spec["id"] or spec["classes"] or spec["block"]):
        return None
    return spec


def _matches_part(tree, idx, spec):
    node = tree.nodes[idx]
    if spec["tag"] and node["tag"] != spec["tag"]:
        return False
    if spec["id"] is not None and node["attrs"].get("id") != spec["id"]:
        return False
    classes = (node["attrs"].get("class") or "").split()
    if any(c not in classes for c in spec["classes"]):
        return False
    if spec["block"] is not None and node["attrs"].get("data-nm-block") != spec["block"]:
        return False
    if spec["nth"] is not None:
        parent = node["parent"]
        if parent is None:
            siblings = [n["index"] for n in tree.nodes if n["parent"] is None and n["tag"] == node["tag"]]
        else:
            siblings = [c for c in tree.nodes[parent]["children"] if tree.nodes[c]["tag"] == node["tag"]]
        if siblings.index(idx) + 1 != spec["nth"]:
            return False
    return True


def find_by_selector(tree, selector):
    """Индексы узлов под цепочку 'a > b > c' (формат селекторов конструктора)."""
    selector = str(selector or "").strip()
    if not selector or re.search(r"[\s+~]", re.sub(r"\s*>\s*", ">", re.sub(r"\[[^\]]*\]", "", selector))):
        return []
    parts = [p.strip() for p in selector.split(">")]
    if any(not p for p in parts):
        return []
    specs = [_parse_part(p) for p in parts]
    if any(s is None for s in specs):
        return []
    found = []
    for idx in range(len(tree.nodes)):
        if not _matches_part(tree, idx, specs[-1]):
            continue
        cur = tree.nodes[idx]["parent"]
        ok = True
        for spec in reversed(specs[:-1]):
            if cur is None or not _matches_part(tree, cur, spec):
                ok = False
                break
            cur = tree.nodes[cur]["parent"]
        if ok:
            found.append(idx)
    return found


def _norm(value):
    return " ".join(html.unescape(str(value or "")).split())


def _plain_inner(tree, idx):
    node = tree.nodes[idx]
    if node["close_start"] is None:
        return None
    inner = tree.source[node["open_end"]:node["close_start"]]
    return None if "<" in inner else inner


def _by_text(tree, value):
    return [
        n["index"] for n in tree.nodes
        if (inner := _plain_inner(tree, n["index"])) is not None and _norm(inner) == _norm(value)
    ]


def _replace_text(source, selector, before, after):
    tree = _Tree(source)
    matches = find_by_selector(tree, selector)
    candidates = [
        idx for idx in matches
        if (inner := _plain_inner(tree, idx)) is not None and _norm(inner) == _norm(before)
    ]
    if not candidates and _norm(before):
        # Селектор мог измениться: берём единственный элемент с исходным текстом.
        by_text = _by_text(tree, before)
        if len(by_text) == 1:
            candidates = by_text
    if len(candidates) != 1:
        # Правка уже применена ранее.
        if len(matches) == 1:
            inner = _plain_inner(tree, matches[0])
            if inner is not None and _norm(inner) == _norm(after):
                return source
        return None
    node = tree.nodes[candidates[0]]
    inner = source[node["open_end"]:node["close_start"]]
    lead = inner[:len(inner) - len(inner.lstrip())]
    trail = inner[len(inner.rstrip()):]
    return source[:node["open_end"]] + lead + html.escape(after, quote=False) + trail + source[node["close_start"]:]


_STYLE_NAMES = {"bg": r"background(?:-color)?", "color": r"color", "font": r"font-size"}
_CSS_NAMES = {"bg": "background-color", "color": "color", "font": "font-size"}
_STYLE_ATTR = re.compile(r"""\sstyle\s*=\s*("[^"]*"|'[^']*')""", re.I)


def _set_style(source, selector, prop, value, anchor_text=""):
    value = str(value or "").strip()
    if not _SAFE_VALUE.match(value) or "url" in value.lower() or "expression" in value.lower():
        return None
    tree = _Tree(source)
    matches = find_by_selector(tree, selector)
    if len(matches) != 1 and anchor_text:
        by_text = _by_text(tree, anchor_text)
        if len(by_text) == 1:
            matches = by_text
    if len(matches) != 1:
        return None
    node = tree.nodes[matches[0]]
    markup = source[node["start"]:node["open_end"]]
    m = _STYLE_ATTR.search(markup)
    previous = m.group(1)[1:-1] if m else ""
    kept = [
        d.strip() for d in previous.split(";")
        if d.strip() and not re.match(rf"^{_STYLE_NAMES[prop]}\s*:", d.strip(), re.I)
    ]
    kept.append(f"{_CSS_NAMES[prop]}: {html.escape(value, quote=True)}")
    new_style = "; ".join(kept) + ";"
    if m:
        new_markup = markup[:m.start()] + f' style="{new_style}"' + markup[m.end():]
    else:
        insert_at = len(markup) - (2 if markup.endswith("/>") else 1)
        new_markup = markup[:insert_at].rstrip() + f' style="{new_style}"' + markup[insert_at:]
    return source[:node["start"]] + new_markup + source[node["open_end"]:]


def apply_constructor_changes(message, workspace_files, allowed_files=None):
    """Применяет правки конструктора напрямую.

    Возвращает {file: content} либо None, если сообщение не из конструктора или
    содержит правки, которые надёжнее поручить модели (перемещения, удаления, блоки и т.п.).
    """
    changes = parse_changes(message)
    if not changes:
        return None
    page = page_of(message)
    if not page or page not in workspace_files:
        return None
    if allowed_files is not None and page not in set(allowed_files):
        return None
    merged = coalesce(changes)
    if not merged or any(c["kind"] == "other" for c in merged):
        return None
    source = workspace_files[page].replace("\r\n", "\n")
    updated = source
    anchors = {}
    for c in merged:
        if c["kind"] == "text":
            result = _replace_text(updated, c["selector"], c["before"], c["after"])
            if result is None:
                return None
            updated = result
            anchors[c["selector"]] = c["after"]
    for c in merged:
        if c["kind"] in {"bg", "color", "font"}:
            value = c["after"] or c["summary"].split("->")[-1].strip()
            result = _set_style(updated, c["selector"], c["kind"], value, anchors.get(c["selector"], ""))
            if result is None:
                return None
            updated = result
    if updated == source:
        return None
    return {page: updated}
