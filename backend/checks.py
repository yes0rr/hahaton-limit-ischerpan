import json
import re
from collections import Counter
from html import unescape
from typing import Any, Dict, List

from . import page_creation
from .sandbox import PRIMARY_SITE_SLUG, get_site_allowed_files, is_safe_new_site_file
from .ollama_agent import _is_dangerous_request, _new_page_has_unsafe_script, requested_price


def evaluate_handover_gate(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    Реализует handover_rule из task_template.json:
    Передать агенту можно, только если заполнены все обязательные поля,
    acceptance_checks содержит хотя бы один непустой критерий,
    unresolved_critical_questions пуст и человек явно подтвердил карточку.
    """
    reasons: List[str] = []

    if task.get("out_of_scope_warning"):
        reasons.append(str(task["out_of_scope_warning"]))

    joined_task_text = " ".join(
        [str(task.get(k, "") or "") for k in ("source_message", "page", "change", "expected_result")]
        + [str(f) for f in (task.get("files") or [])]
    )
    from .ollama_agent import strip_benign_script_mentions
    gate_text = strip_benign_script_mentions(joined_task_text)
    if _is_dangerous_request(joined_task_text) or re.search(r"(?:\.\.[/\\]|\.env\b|server\.py\b|backend[/\\]|db\.py\b|/etc/passwd|javascript\s*:)", gate_text, re.I):
        reasons.append("Запрос содержит недопустимые пути (../, .env, server.py, backend/) или небезопасный код (XSS).")

    if task.get("status") == "declined":
        reasons.append("Задача отклонена (вне рамок или небезопасна).")

    field_labels = {
        "source_message": "Исходное сообщение",
        "title": "Название задачи",
        "page": "Страница сайта",
        "change": "Что изменить",
        "expected_result": "Ожидаемый результат",
    }
    for key, label in field_labels.items():
        if not str(task.get(key, "")).strip():
            reasons.append(f"Не заполнено обязательное поле: «{label}».")

    checks = [c.strip() for c in (task.get("acceptance_checks") or []) if str(c).strip()]
    if not checks:
        reasons.append("Добавьте хотя бы один критерий приёмки.")

    unresolved = [q.strip() for q in (task.get("unresolved_critical_questions") or []) if str(q).strip()]
    if unresolved:
        n = len(unresolved)
        if n % 10 == 1 and n % 100 != 11:
            q_word = f"{n} критический вопрос"
        elif 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
            q_word = f"{n} критических вопроса"
        else:
            q_word = f"{n} критических вопросов"
        reasons.append(
            f"Остались нерешённые уточнения ({q_word}) — уточните у заказчика и закройте их."
        )

    if not task.get("human_confirmed"):
        reasons.append("Нет явного подтверждения человека (поставьте галочку «Подтверждаю задачу»).")

    return {
        "can_handover": len(reasons) == 0,
        "reasons": reasons,
    }


def css_structure_is_valid(css: str) -> bool:
    tokens = re.compile(r"""/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\\.|[{}();\[\]]""")
    depth = 0
    inner = []
    start = 0
    for match in tokens.finditer(css):
        token = match[0]
        if token in ("(", "["):
            inner.append(")" if token == "(" else "]")
        elif token in (")", "]"):
            if not inner or inner.pop() != token:
                return False
        elif inner:
            continue
        elif token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
            if depth < 0:
                return False
            if depth == 0:
                start = match.end()
        elif token == ";" and depth == 0:
            statement = re.sub(r"/\*[\s\S]*?\*/", "", css[start:match.start()]).strip()
            if statement and not statement.startswith("@"):
                return False
            start = match.end()
    tail = re.sub(r"/\*[\s\S]*?\*/", "", css[start:]).strip()
    return depth == 0 and not inner and not tail


_PRICE_VALUE = r"((?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?)"


def _price_number(value: str) -> float:
    return float(re.sub(r"[ \u00a0\u202f]", "", value).replace(",", "."))


def _price_values(source: str):
    # Пробел внутри числа («8 500 ₽») считается разделителем тысяч, а не концом цены.
    prices = re.findall(r"<[^>]+\bclass\s*=\s*['\"][^'\"]*\bprice\b[^'\"]*['\"][^>]*>\s*" + _PRICE_VALUE, source, re.I)
    order = re.findall(r"\bdata-price\s*=\s*['\"]\s*" + _PRICE_VALUE + r"\s*['\"]", source, re.I)
    return [[_price_number(value) for value in group] for group in (prices, order)]


def _catalog_cards(source: str):
    for match in re.finditer(r"<article\b[^>]*>[\s\S]*?</article\s*>", source, re.I):
        card = match[0]
        heading = re.search(r"<h[1-6]\b[^>]*>([\s\S]*?)</h[1-6]\s*>", card, re.I)
        if heading:
            title = unescape(re.sub(r"<[^>]+>", "", heading[1]))
            yield " ".join(title.casefold().split()), card


_ALL_PAGES_RE = re.compile(
    r"\b(?:на\s+)?всех\s+(?:\d+\s+)?(?:html[- ]?)?страниц\w*|\bвсе\s+(?:\d+\s+)?(?:html[- ]?)?страниц\w*"
    r"|\bкажд\w+\s+страниц\w*|\ball\s+(?:\d+\s+)?pages\b",
    re.I,
)


def _all_pages_coverage(task, base_files, proposed_files):
    """Если задача явно касается всех страниц, проверяем, что заменяемый фрагмент не остался на других страницах.

    Возвращает предупреждение (warn), а не ошибку: человек сам решает, принимать ли частичную правку.
    """
    text = " ".join(str(task.get(k) or "") for k in ("source_message", "change", "expected_result"))
    if not _ALL_PAGES_RE.search(text):
        return None
    old_tokens = []
    for m in re.finditer(r"[«\"]([^«»\"]{1,60})[»\"]\s*(?:на|→|->)\s*[«\"]([^«»\"]{1,60})[»\"]", text):
        old_tokens.append(m.group(1).strip())
    for m in re.finditer(r"\b(?:с|вместо)\s+(20\d{2})\s*(?:года?\s+)?(?:на|→|->)\s+20\d{2}\b", text, re.I):
        old_tokens.append(m.group(1))
    if not old_tokens:
        years = re.findall(r"\b20\d{2}\b", text)
        if len(years) >= 2 and years[0] != years[-1] and re.search(r"год|подвал|footer|©", text, re.I):
            old_tokens.append(years[0])
    old_tokens = [t for t in dict.fromkeys(old_tokens) if t]
    if not old_tokens:
        return None
    site_after = {**base_files, **proposed_files}
    leftovers = []
    for token in old_tokens:
        present = [
            name for name, content in base_files.items()
            if name.lower().endswith((".html", ".htm")) and token in content
        ]
        if len(present) < 2:
            continue
        missing = [name for name in present if token in (site_after.get(name) or "")]
        if missing and len(missing) < len(present):
            leftovers.append((token, missing, present))
    if not leftovers:
        return None
    parts = [
        f"«{token}» остался в {', '.join(missing)} (было на {len(present)} страницах)"
        for token, missing, present in leftovers
    ]
    return {
        "id": "all_pages_coverage",
        "title": "Правка на всех страницах",
        "status": "warn",
        "detail": "Задача касается всех страниц, но " + "; ".join(parts) + ". Проверьте diff перед принятием.",
    }



def run_auto_checks(
    task: Dict[str, Any],
    base_files: Dict[str, str],
    proposed_files: Dict[str, str],
    changed_files: List[str],
    out_of_scope_files: List[str],
) -> List[Dict[str, Any]]:
    """
    Автоматические проверки критериев приёмки (отображаются отдельно от ручных отметок человека).
    """
    results: List[Dict[str, Any]] = []

    # 0. Наличие реальных изменений
    if not changed_files:
        results.append(
            {
                "id": "has_changes",
                "title": "Наличие изменений в файлах сайта",
                "status": "fail",
                "detail": "Агент не изменил ни одного файла сайта.",
            }
        )

    # 1. Песочница
    allowed_set = set(get_site_allowed_files(task.get("site_slug", PRIMARY_SITE_SLUG)))
    declared = set(task.get("files") or [])
    all_allowed = all(f in allowed_set or (f in declared and is_safe_new_site_file(f)) for f in proposed_files)
    results.append(
        {
            "id": "sandbox_only",
            "title": "Ограничение песочницы (только файлы site/)",
            "status": "pass" if all_allowed else "fail",
            "detail": (
                f"Изменены только разрешённые файлы: {', '.join(changed_files) or 'нет изменений'}."
                if all_allowed
                else "Обнаружена попытка выхода за пределы папки site/."
            ),
        }
    )

    # 2. Защита от выхода за список файлов задачи
    if out_of_scope_files:
        results.append(
            {
                "id": "scope_files",
                "title": "Границы задачи (файлы из карточки)",
                "status": "warn",
                "detail": f"Затронуты файлы, не указанные в карточке: {', '.join(out_of_scope_files)}. Требуется отдельное подтверждение человека.",
            }
        )
    else:
        results.append(
            {
                "id": "scope_files",
                "title": "Границы задачи (файлы из карточки)",
                "status": "pass",
                "detail": "Агент изменил только файлы, заявленные в карточке задачи.",
            }
        )

    # 2b. Задача «на всех страницах»: предупреждаем, если старый фрагмент остался на части страниц.
    coverage = _all_pages_coverage(task, base_files, proposed_files)
    if coverage:
        results.append(coverage)

    # 3. Сохранность ключевых ссылок
    if "index.html" in changed_files and "lesson.html?id=" in base_files.get("index.html", ""):
        idx_html = proposed_files.get("index.html", "")
        has_lesson_link = "lesson.html?id=" in idx_html
        results.append(
            {
                "id": "keep_catalog_link",
                "title": "Сохранность ссылки на карточку занятия (lesson.html?id=...)",
                "status": "pass" if has_lesson_link else "fail",
                "detail": (
                    "Ссылка перехода на lesson.html?id=... сохранена."
                    if has_lesson_link
                    else "ОШИБКА: ссылка lesson.html?id=... потеряна или изменена!"
                ),
            }
        )

    if "lesson.html" in changed_files and "signup.html?lesson=" in base_files.get("lesson.html", ""):
        les_html = proposed_files.get("lesson.html", "")
        has_signup_link = "signup.html?lesson=" in les_html
        results.append(
            {
                "id": "keep_signup_link",
                "title": "Сохранность ссылки на форму записи (signup.html?lesson=...)",
                "status": "pass" if has_signup_link else "fail",
                "detail": (
                    "Ссылка перехода на signup.html?lesson=... сохранена."
                    if has_signup_link
                    else "ОШИБКА: ссылка на форму записи signup.html?lesson=... сломана!"
                ),
            }
        )

    # 4. Проверка ожидаемых текстов в кавычках из задачи
    combined_req = f"{task.get('change', '')} {task.get('expected_result', '')}"
    quoted = re.findall(r"[«\"]([^»\"]{2,45})[»\"]", combined_req)
    # Берём целевые фразы (игнорируем те, что уже были и просили заменить "с X на Y")
    all_new_text = "\n".join(proposed_files.values())
    found_targets = []
    for q in quoted:
        if f"«{q}» на" in combined_req or f"\"{q}\" на" in combined_req or f"опечатка: «{q}»" in task.get("source_message", ""):
            continue
        if q in all_new_text and q not in found_targets:
            found_targets.append(q)
    if found_targets:
        results.append(
            {
                "id": "expected_text",
                "title": "Проверка целевого текста из карточки",
                "status": "pass",
                "detail": f"В обновлённых файлах найдены ожидаемые фрагменты: {', '.join(f'«{t}»' for t in found_targets[:4])}.",
            }
        )

    # 5. Базовая целостность HTML
    broken_html = []
    checked_html = []
    required_tags = ("<html", "</html>", "<body")
    for f in changed_files:
        if f.lower().endswith((".html", ".htm")):
            previous = base_files.get(f, "").lower()
            if f in base_files and not all(tag in previous for tag in required_tags):
                continue
            checked_html.append(f)
            txt = proposed_files.get(f, "").lower()
            if not all(tag in txt for tag in required_tags):
                broken_html.append(f)
    if checked_html:
        results.append(
            {
                "id": "html_integrity",
                "title": "Целостность HTML-структуры",
                "status": "pass" if not broken_html else "fail",
                "detail": (
                    "Теги html/body сохранены корректно."
                    if not broken_html
                    else f"Повреждена базовая структура HTML в: {', '.join(broken_html)}."
                ),
            }
        )

    checked_css = [f for f in changed_files if f.lower().endswith(".css")]
    if checked_css:
        broken = [f for f in checked_css if not css_structure_is_valid(proposed_files.get(f, ""))]
        results.append({
            "id": "css_structure", "title": "Структура CSS", "status": "fail" if broken else "pass",
            "detail": f"Незакрытые блоки или свойства вне правил: {', '.join(broken)}." if broken else "Блоки CSS закрыты.",
        })

    js_found = js_syntax_problems(proposed_files, changed_files, base_files)
    if any(_is_js_file(f) or _is_html_file(f) for f in changed_files):
        results.append({
            "id": "js_syntax", "title": "Синтаксис JavaScript (скобки и запятые)",
            "status": "fail" if js_found else "pass",
            "detail": js_syntax_error_text(js_found) if js_found else "Скобки JS парные, запятые между элементами массивов и объектов на месте.",
        })

    source = str(task.get("source_message") or "")
    if page_creation.menu_link_requested(source):
        site_after = {**base_files, **proposed_files}
        for target in changed_files:
            if target in base_files or not target.lower().endswith((".html", ".htm")):
                continue
            missing = page_creation.menu_updates(
                {name: content for name, content in site_after.items() if name in declared},
                target, source,
            )
            link_exists = any(
                name != target and name.lower().endswith((".html", ".htm"))
                and page_creation.links_to(content, name, target)
                for name, content in site_after.items()
            )
            if missing or not link_exists:
                results.append({
                    "id": f"menu_link:{target}", "title": "Ссылка на новую страницу",
                    "status": "fail", "detail": f"Добавьте ссылку на {target} в меню подтверждённых страниц.",
                })

    original_request = str(task.get("source_message") or "")
    confirmed_price = requested_price(str(task.get("change") or ""))
    price = confirmed_price if confirmed_price is not None else requested_price(original_request)
    add_position = re.search(r"\bдобав\w*\b.{0,45}\b(?:позици|блюд|напиток|товар)\w*", original_request, re.I)
    price_target = re.search(
        r"\bцен[уыа]\s+([^!\n]{1,90}?)\s+(?:с\s+\d[^\n]{0,20}?\s+)?на\s+[-−–]?\d",
        original_request, re.I,
    ) or re.search(
        r"\b(?:change|set|update)\s+([^!\n]{1,60}?)\s+price\s+to\s+[-−–]?\d",
        original_request, re.I,
    )
    product = " ".join(price_target[1].strip(" «»\"'").casefold().split()) if price_target else ""
    old_titles, new_titles = Counter(), Counter()
    for name in changed_files:
        if not name.lower().endswith((".html", ".htm")):
            continue
        old, new = base_files.get(name, ""), proposed_files.get(name, "")
        old_cards, new_cards = list(_catalog_cards(old)), list(_catalog_cards(new))
        if add_position:
            old_titles.update(title for title, _ in old_cards)
            new_titles.update(title for title, _ in new_cards)

        if price is None:
            continue
        old_product = [card for title, card in old_cards if title == product]
        if len(old_product) == 1:
            new_product = [card for title, card in new_cards if title == product]
            display_price, order_price = _price_values(new_product[0]) if len(new_product) == 1 else ([], [])
            _, old_order = _price_values(old_product[0])
            valid = price > 0 and display_price == [price] and (not old_order or order_price == [price])
        else:
            old_prices, old_order = _price_values(old)
            if not old_prices:
                continue
            new_prices, new_order = _price_values(new)
            valid = price > 0 and new_prices.count(price) > old_prices.count(price)
            if old_order and old_prices == old_order:
                valid = valid and new_prices == new_order
            # Проверяем, что заголовок <h3>/<h4> существующей карточки не испорчен дописанной ценой
            if valid:
                old_h = {
                    " ".join(unescape(re.sub(r"<[^>]+>", "", m)).casefold().split())
                    for m in re.findall(r"<h[2-4]\b[^>]*>([\s\S]*?)</h[2-4]\s*>", old, re.I)
                }
                new_h = {
                    " ".join(unescape(re.sub(r"<[^>]+>", "", m)).casefold().split())
                    for m in re.findall(r"<h[2-4]\b[^>]*>([\s\S]*?)</h[2-4]\s*>", new, re.I)
                }
                price_token = str(int(price)) if float(price).is_integer() else str(price)
                for nt in new_h - old_h:
                    if price_token in nt and any(ot and nt.startswith(ot) and price_token not in ot for ot in old_h):
                        valid = False
                        break
        results.append({
            "id": f"price_integrity:{name}", "title": "Цена в карточках и заказе",
            "status": "pass" if valid else "fail",
            "detail": f"Проверьте запрошенную цену и её значение в data-price в {name}." if not valid else f"Цена проверена в {name}.",
        })
    if add_position and old_titles and (sum(new_titles.values()) <= sum(old_titles.values()) or old_titles - new_titles):
        results.append({
            "id": "preserve_cards:catalog", "title": "Сохранность существующих позиций",
            "status": "fail", "detail": "Добавление позиции должно сохранить существующие карточки.",
        })

    filter_requested = bool(re.search(r"\bфильтр\w*\b", original_request + " " + str(task.get("change") or ""), re.I))
    if filter_requested:
        changed_js_text = "\n".join(
            proposed_files.get(fn, "") for fn in changed_files if fn.lower().endswith(".js")
        )
        for name in changed_files:
            if not name.lower().endswith((".html", ".htm")):
                continue
            old_h, new_h = base_files.get(name, ""), proposed_files.get(name, "")
            old_cb = len(re.findall(r"<input\b[^>]*type\s*=\s*['\"]?checkbox['\"]?", old_h, re.I))
            new_cb = len(re.findall(r"<input\b[^>]*type\s*=\s*['\"]?checkbox['\"]?", new_h, re.I))
            if new_cb > old_cb:
                old_scripts = "\n".join(re.findall(r"<script\b[^>]*>([\s\S]*?)</script\s*>", old_h, re.I))
                new_scripts = "\n".join(re.findall(r"<script\b[^>]*>([\s\S]*?)</script\s*>", new_h, re.I))
                script_changed = (new_scripts != old_scripts) or bool(changed_js_text.strip())
                combined_js = new_scripts + "\n" + changed_js_text
                has_handler = bool(re.search(r"addEventListener\s*\(|\bon(?:change|click)\s*=|\.filter\s*\(", combined_js, re.I))
                if not script_changed or not has_handler:
                    results.append({
                        "id": f"filter_logic:{name}",
                        "title": "Логика фильтрации в JS",
                        "status": "fail",
                        "detail": f"В {name} добавлен чекбокс фильтра без рабочего JavaScript-обработчика фильтрации.",
                    })

    xss_files = []
    for f in changed_files:
        if f.endswith((".html", ".htm")):
            old_t = (base_files.get(f) or "").casefold()
            new_t = (proposed_files.get(f) or "").casefold()
            new_page_ok = not old_t.strip() and not _new_page_has_unsafe_script(proposed_files.get(f) or "", base_files)
            if ("<script" in new_t and new_t.count("<script") > old_t.count("<script") and not new_page_ok) or (
                re.search(r"(?:javascript\s*:|on(?:error|load|mouseover)\s*=)", new_t)
                and not re.search(r"(?:javascript\s*:|on(?:error|load|mouseover)\s*=)", old_t)
            ):
                xss_files.append(f)
    if xss_files:
        results.append({
            "id": "xss_guard",
            "title": "Защита от XSS-инъекций",
            "status": "fail",
            "detail": f"Обнаружено внедрение <script> или небезопасного inline-обработчика в: {', '.join(xss_files)}.",
        })

    known_fonts = {
        "serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-sans-serif",
        "ui-serif", "ui-monospace", "arial", "helvetica", "helvetica neue", "georgia",
        "times new roman", "times", "verdana", "tahoma", "trebuchet ms", "courier new", "courier",
        "segoe ui", "inherit", "initial", "unset", "-apple-system", "blinkmacsystemfont",
    }
    all_proposed = "\n".join(proposed_files.values())
    declared_faces = {
        m.strip(" '\"\t").casefold()
        for m in re.findall(r"@font-face\s*\{[^}]*font-family\s*:\s*([^;}\n]+)", all_proposed, re.I | re.S)
    }
    linked_fonts = "\n".join(re.findall(r"<link\b[^>]*fonts\.googleapis\.com[^>]*>", all_proposed, re.I)).casefold()
    unknown_fonts = []
    for f in changed_files:
        if f.endswith((".css", ".html", ".htm")):
            old_ff = set(re.findall(r"font-family\s*:\s*([^;}\n]+)", base_files.get(f) or "", re.I))
            new_ff = set(re.findall(r"font-family\s*:\s*([^;}\n]+)", proposed_files.get(f) or "", re.I))
            for decl in (new_ff - old_ff):
                for part in decl.split(","):
                    fname = part.strip().strip("'\"").strip()
                    low = fname.casefold()
                    if not low or low.startswith("var("):
                        continue
                    if low in known_fonts or low in declared_faces:
                        continue
                    if low.replace(" ", "+") in linked_fonts or low in linked_fonts:
                        continue
                    if fname not in unknown_fonts:
                        unknown_fonts.append(fname)
    if unknown_fonts:
        results.append({
            "id": "font_exists",
            "title": "Проверка существования шрифта",
            "status": "fail",
            "detail": f"Добавлен неподключённый или несуществующий шрифт: {', '.join(unknown_fonts[:4])}. Подключите @font-face / Google Fonts или используйте стандартный шрифт.",
        })

    return results


# ---------------------------------------------------------------------------
# Проверка синтаксиса JavaScript на чистом Python (node на сервере не требуется)
# ---------------------------------------------------------------------------
"""Чистая Python-проверка синтаксической структуры JavaScript (без node).

Проверяются баланс и вложенность скобок (), [], {} и пропущенные запятые
между элементами массивов и свойствами объектов. Лексер пропускает строки,
шаблонные строки с выражениями, комментарии и regex-литералы.
"""

_ID_START = re.compile(r"[^\W\d]|[$\\]")
_ID_PART = re.compile(r"\w|[$\\\u200c\u200d]")
_NUMBER = re.compile(
    r"0[xX][0-9a-fA-F_]+n?|0[bB][01_]+n?|0[oO][0-7_]+n?"
    r"|(?:\d[\d_]*)?\.\d[\d_]*(?:[eE][+-]?\d+)?n?|\d[\d_]*\.?(?:[eE][+-]?\d+)?n?"
)

_PUNCT3 = ("===", "!==", "**=", "<<=", ">>=", ">>>", "...", "&&=", "||=", "??=")
_PUNCT2 = (
    "=>", "==", "!=", "<=", ">=", "&&", "||", "??", "?.", "++", "--", "**", "<<", ">>",
    "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
)

_VALUE_WORDS = {"this", "super", "true", "false", "null"}
_NON_VALUE_WORDS = {
    "if", "for", "while", "with", "switch", "catch", "try", "function", "class", "var", "let", "const",
    "break", "continue", "debugger", "import", "export", "case", "else", "do", "finally", "return",
    "throw", "typeof", "void", "delete", "new", "in", "instanceof", "yield", "await", "default",
    "extends",
}
_CONTROL_PAREN = {"if", "for", "while", "with", "switch", "catch"}
_WORD_OPERATORS = {"in", "instanceof"}
_DECL_WORDS = {"var", "let", "const"}

_CONT_PUNCT = {
    "+", "-", "*", "/", "%", "**", "=", "==", "===", "!=", "!==", "<", ">", "<=", ">=",
    "&&", "||", "??", "&", "|", "^", "<<", ">>", ">>>", "+=", "-=", "*=", "/=", "%=",
    "**=", "<<=", ">>=", ">>>=", "&=", "|=", "^=", "&&=", "||=", "??=", "?", ":", ".",
    "?.", "(", "[", "=>", ",",
}


class _Tok:
    __slots__ = ("kind", "value", "line", "nl", "start", "end", "role")

    def __init__(self, kind, value, line, nl, start, end):
        self.kind = kind
        self.value = value
        self.line = line
        self.nl = nl
        self.start = start
        self.end = end
        self.role = ""

    def is_(self, value):
        return self.kind == "punct" and self.value == value

    @property
    def ends_value(self):
        if self.kind in ("num", "str", "tmpl", "regex"):
            return True
        if self.kind == "name":
            if self.value in _VALUE_WORDS:
                return True
            return self.value not in _NON_VALUE_WORDS
        if self.kind == "punct":
            if self.value in (")", "]", "++", "--"):
                return True
            if self.value == "}":
                return self.role == "object"
        return False

    def __repr__(self):
        return f"<{self.kind} {self.value!r} L{self.line} {self.role}>"


class _LexError(Exception):
    def __init__(self, message, line):
        super().__init__(message)
        self.message = message
        self.line = line


def _regex_allowed(prev):
    if prev is None:
        return True
    if prev.kind == "punct":
        if prev.value in (")", "]", "++", "--"):
            return False
        if prev.value == "}":
            return prev.role != "object"
        return True
    if prev.kind == "name":
        return not prev.ends_value
    return False


def _tokenize(src):
    tokens = []
    n = len(src)
    i = 0
    line = 1
    nl = True
    # modes: "tmpl" — текст шаблонной строки; int — глубина '{' внутри выражения шаблона
    modes = []

    def prev_sig():
        return tokens[-1] if tokens else None

    def scan_template(start, start_line, had_nl):
        nonlocal i, line, nl
        while i < n:
            ch = src[i]
            if ch == "\\":
                if i + 1 < n and src[i + 1] == "\n":
                    line += 1
                i += 2
                continue
            if ch == "`":
                i += 1
                modes.pop()
                tokens.append(_Tok("tmpl", src[start:i], start_line, had_nl, start, i))
                nl = False
                return
            if ch == "$" and i + 1 < n and src[i + 1] == "{":
                tokens.append(_Tok("tmpl", src[start:i], start_line, had_nl, start, i))
                tokens.append(_Tok("punct", "${", line, False, i, i + 2))
                modes.append(0)
                i += 2
                nl = False
                return
            if ch == "\n":
                line += 1
            i += 1
        raise _LexError("незакрытая шаблонная строка", start_line)

    while i < n:
        if modes and modes[-1] == "tmpl":
            scan_template(i, line, nl)
            continue

        c = src[i]
        if c in " \t\r\f\v\u00a0\ufeff\u2028\u2029":
            i += 1
            continue
        if c == "\n":
            line += 1
            nl = True
            i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            if j < 0:
                raise _LexError("незакрытый многострочный комментарий", line)
            if "\n" in src[i:j]:
                line += src.count("\n", i, j)
                nl = True
            i = j + 2
            continue
        if src.startswith("<!--", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("-->", i) and nl:
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if i == 0 and src.startswith("#!", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue

        start = i
        start_line = line
        had_nl = nl
        nl = False

        if c in "'\"":
            i += 1
            while i < n and src[i] != c:
                if src[i] == "\\":
                    if i + 1 < n and src[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if src[i] == "\n":
                    raise _LexError("незакрытая строка", start_line)
                i += 1
            if i >= n:
                raise _LexError("незакрытая строка", start_line)
            i += 1
            tokens.append(_Tok("str", src[start:i], start_line, had_nl, start, i))
            continue

        if c == "`":
            i += 1
            modes.append("tmpl")
            scan_template(i, start_line, had_nl)
            continue

        if c == "/" and _regex_allowed(prev_sig()):
            i += 1
            in_class = False
            while i < n:
                ch = src[i]
                if ch == "\\":
                    i += 2
                    continue
                if ch == "\n":
                    raise _LexError("незакрытый regex-литерал", start_line)
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    break
                i += 1
            if i >= n or src[i] != "/":
                raise _LexError("незакрытый regex-литерал", start_line)
            i += 1
            while i < n and _ID_PART.match(src[i]):
                i += 1
            tokens.append(_Tok("regex", src[start:i], start_line, had_nl, start, i))
            continue

        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            m = _NUMBER.match(src, i)
            i = m.end()
            tokens.append(_Tok("num", m.group(0), start_line, had_nl, start, i))
            continue

        if _ID_START.match(c):
            i += 1
            while i < n and _ID_PART.match(src[i]):
                i += 1
            tokens.append(_Tok("name", src[start:i], start_line, had_nl, start, i))
            continue

        if c == "#" and i + 1 < n and _ID_START.match(src[i + 1]):
            i += 2
            while i < n and _ID_PART.match(src[i]):
                i += 1
            tokens.append(_Tok("name", src[start:i], start_line, had_nl, start, i))
            continue

        three = src[i:i + 3]
        two = src[i:i + 2]
        if three in _PUNCT3:
            value = three
        elif two in _PUNCT2:
            value = two
        else:
            value = c
        i += len(value)

        if value == "}" and modes and isinstance(modes[-1], int):
            if modes[-1] == 0:
                modes.pop()  # конец выражения внутри шаблонной строки
                tok = _Tok("punct", "}", start_line, had_nl, start, i)
                tok.role = "tmpl_end"
                tokens.append(tok)
                continue
            modes[-1] -= 1
        elif value == "{" and modes and isinstance(modes[-1], int):
            modes[-1] += 1
        tokens.append(_Tok("punct", value, start_line, had_nl, start, i))

    if modes:
        raise _LexError("незакрытая шаблонная строка", line)
    tokens.append(_Tok("eof", "", line, nl, n, n))
    return tokens


_PAIRS = {")": "(", "]": "[", "}": "{"}


class _Frame:
    __slots__ = ("kind", "role", "state", "open")

    def __init__(self, kind, role=""):
        self.kind = kind      # paren | bracket | brace | template
        self.role = role      # for brace: object | block | class | switch
        self.state = "start"  # start | after_value
        self.open = None


def _class_before(tokens, idx):
    j = idx - 1
    depth = 0
    while j >= 0:
        t = tokens[j]
        if t.kind == "punct" and t.value in (")", "]", "}"):
            depth += 1
        elif t.kind == "punct" and t.value in ("(", "[", "{"):
            if depth == 0:
                return False
            depth -= 1
        elif depth == 0 and t.kind == "punct" and t.value == ";":
            return False
        elif depth == 0 and t.kind == "name" and t.value == "class":
            return True
        j -= 1
    return False


def _colon_brace_role(tokens, colon_idx, stack):
    top = stack[-1]
    if top.kind == "brace" and top.role == "object":
        return "object"
    j = colon_idx - 1
    depth = 0
    ternary = 0
    while j >= 0:
        t = tokens[j]
        if t.kind == "punct" and t.value in (")", "]", "}"):
            depth += 1
        elif t.kind == "punct" and t.value in ("(", "[", "{", "${"):
            if depth == 0:
                break
            depth -= 1
        elif depth == 0 and t.kind == "punct" and t.value in (";", ","):
            break
        elif depth == 0 and t.kind == "name" and t.value in ("case", "default"):
            return "block"
        elif depth == 0 and t.kind == "punct" and t.value == "?":
            return "object"
        j -= 1
    before = tokens[colon_idx - 1] if colon_idx > 0 else None
    prev2 = tokens[colon_idx - 2] if colon_idx >= 2 else None
    if before is not None and (before.kind == "name" or before.kind in ("str", "num")):
        if prev2 is None or prev2.nl or (prev2.kind == "punct" and prev2.value in (";", "{", "}", ":")):
            return "block"
    return "object"


def _brace_role(tokens, idx, stack):
    prev = tokens[idx - 1] if idx > 0 else None
    if prev is None:
        return "block"
    if prev.kind == "punct":
        v = prev.value
        if v == ")":
            # function (...) {, if (...) {, а также стрелка/группировка — тело блока
            return "block"
        if v == ":":
            return _colon_brace_role(tokens, idx - 1, stack)
        if v in ("(", "[", ",", "?", "=", "&&", "||", "??", "${", "...", "!", "~", "+", "-", "*", "/", "%", "**",
                 "&", "|", "^", "<", ">", "<=", ">=", "==", "===", "!=", "!=="):
            return "object"
        return "block"
    if prev.kind == "name":
        w = prev.value
        if w in ("else", "do", "try", "finally"):
            return "block"
        if w in ("return", "throw", "case", "yield", "await", "default", "typeof", "void", "delete", "new",
                 "in", "instanceof"):
            return "object"
        if w == "class" or _class_before(tokens, idx):
            return "class"
        return "block"
    return "block"


def _continues_expression(prev, cur):
    if cur.kind == "punct" and cur.value in _CONT_PUNCT and cur.value != ",":
        return True
    if cur.kind == "punct" and cur.value in ("++", "--") and not cur.nl:
        return True
    if cur.kind == "punct" and cur.value == "=":
        return True
    if cur.kind == "name" and cur.value in _WORD_OPERATORS:
        return True
    if cur.kind == "tmpl" and prev is not None and prev.kind == "name":
        return True
    return False


def _continues_container(tokens, i, prev):
    tok = tokens[i]
    # '${' и продолжение шаблонной строки — части одного значения
    if tok.is_("${") and prev is not None and prev.kind == "tmpl":
        return True
    if tok.kind == "tmpl" and prev is not None and (prev.role == "tmpl_end" or prev.is_("${")):
        return True
    if tok.kind == "tmpl" and prev is not None and prev.kind == "tmpl":
        return True
    # 'async function', 'async x =>', 'async () =>'
    if prev is not None and prev.kind == "name" and prev.value == "async" and not tok.nl:
        if (tok.kind == "name" and tok.value in ("function",)) or tok.kind == "name" or tok.is_("("):
            return True
    if tok.is_("*") and prev is not None and prev.kind == "name" and prev.value == "function":
        return True
    # тело функции/метода: ') {', '=> {', а также '{' после имени функции
    if tok.is_("{"):
        role = tok_role_ahead(tokens, i)
        if role in ("block", "class", "switch"):
            if prev is not None and (prev.is_(")") or prev.is_("=>") or prev.kind == "name" or (prev.kind == "punct" and prev.value == "*")):
                return True
    return False


def tok_role_ahead(tokens, i):
    return _brace_role(tokens, i, _ROLE_STACK[0])


_ROLE_STACK = [None]


def analyze_js(src):
    """Список проблем: dict(kind, line, message, fix_at)."""
    try:
        tokens = _tokenize(src)
    except _LexError as error:
        return [{"kind": "lex", "line": error.line, "message": error.message, "fix_at": None}]
    problems = []
    stack = [_Frame("brace", "block")]
    _ROLE_STACK[0] = stack
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        if tok.kind == "eof":
            break
        top = stack[-1]
        prev = tokens[i - 1] if i > 0 else None
        container = top.kind == "bracket" or (top.kind == "brace" and top.role == "object")

        if container and top.state == "after_value" and not tok.is_(",") and not tok.is_(";") and not (
            (top.kind == "bracket" and tok.is_("]")) or (top.kind == "brace" and tok.is_("}"))
        ) and not (top.kind == "bracket" and tok.is_("]")):
            if not _continues_expression(prev, tok) and not _continues_container(tokens, i, prev):
                where = "массиве" if top.kind == "bracket" else "объекте"
                fix = None
                if prev is not None and prev.kind == "punct" and prev.value in ("}", "]") and (
                    tok.is_("{") or (prev.is_("}") and tok.is_("[")) is False and (tok.kind in ("name", "str", "num") or tok.is_("["))
                ):
                    # ']' '[' и '}' '[' могут быть обращением по индексу — не чиним автоматически
                    if tok.is_("{") and (prev.is_("}") or prev.is_("]")):
                        fix = prev.end
                    elif prev.is_("}") and tok.kind in ("name", "str", "num", "punct") and not tok.is_("["):
                        fix = prev.end if top.kind == "brace" or True else None
                problems.append({
                    "kind": "comma", "line": tok.line,
                    "message": f"пропущена запятая в {where} (строка {tok.line})",
                    "fix_at": fix,
                    "prev": prev.value if prev else "",
                    "cur": tok.value,
                })

        if tok.is_(","):
            top.state = "start"
            i += 1
            continue

        if tok.is_(";") :
            top.state = "start"
            i += 1
            continue

        if tok.is_("(") or tok.is_("[") or tok.is_("${"):
            # '[' после значения на том же уровне массива невозможен без продолжения — но '[' как индекс
            frame = _Frame("template" if tok.is_("${") else ("bracket" if tok.is_("[") else "paren"))
            frame.open = tok
            stack.append(frame)
            i += 1
            continue

        if tok.is_(")") or tok.is_("]"):
            opener_kind = "paren" if tok.is_(")") else "bracket"
            if len(stack) > 1 and stack[-1].kind == opener_kind:
                stack.pop()
                _mark_value(stack[-1])
            else:
                problems.append({"kind": "bracket", "line": tok.line,
                                 "message": f"лишняя или непарная закрывающая скобка '{tok.value}' (строка {tok.line})",
                                 "fix_at": None})
                # если скобка закрывает более ранний уровень — снимаем до него
                for depth in range(len(stack) - 1, 0, -1):
                    if stack[depth].kind == opener_kind:
                        del stack[depth:]
                        _mark_value(stack[-1])
                        break
            i += 1
            continue

        if tok.is_("{"):
            role = _brace_role(tokens, i, stack)
            frame = _Frame("brace", role)
            frame.open = tok
            tok.role = role
            stack.append(frame)
            i += 1
            continue

        if tok.is_("}"):
            if tok.role == "tmpl_end":
                if len(stack) > 1 and stack[-1].kind == "template":
                    stack.pop()
                    _mark_value(stack[-1])
                else:
                    problems.append({"kind": "bracket", "line": tok.line,
                                     "message": f"непарная скобка '}}' (строка {tok.line})", "fix_at": None})
                i += 1
                continue
            if len(stack) > 1 and stack[-1].kind == "brace":
                closed = stack.pop()
                tok.role = closed.role
                _mark_value(stack[-1])
            else:
                problems.append({"kind": "bracket", "line": tok.line,
                                 "message": f"лишняя закрывающая скобка '}}' (строка {tok.line})", "fix_at": None})
                for depth in range(len(stack) - 1, 0, -1):
                    if stack[depth].kind == "brace":
                        del stack[depth:]
                        _mark_value(stack[-1])
                        break
            i += 1
            continue

        if tok.kind == "tmpl":
            _mark_value(top)
            i += 1
            continue

        if tok.is_(":"):
            if top.state == "after_value" and (top.kind == "bracket" or (top.kind == "brace" and top.role == "object")):
                top.state = "start"
            i += 1
            continue

        # операторы
        if tok.kind == "punct":
            if top.state == "after_value" and _continues_expression(prev, tok) and tok.value not in ("++", "--"):
                top.state = "start"
            elif tok.value in ("++", "--"):
                pass
            elif tok.value in ("...", "!", "~"):
                top.state = "start"
            i += 1
            continue

        if tok.kind == "name" and tok.value in _WORD_OPERATORS and top.state == "after_value":
            top.state = "start"
            i += 1
            continue

        if tok.kind == "name" and tok.value in ("get", "set", "async") and top.kind == "brace" and top.role == "object":
            nxt = tokens[i + 1]
            if nxt.kind in ("name", "str", "num") or (nxt.kind == "punct" and nxt.value in ("[", "*", "(")):
                if not (nxt.is_("(") and False):
                    top.state = "start"
                    i += 1
                    continue
        if tok.kind == "name" and not tok.ends_value:
            top.state = "start"
            i += 1
            continue

        _mark_value(top)
        i += 1

    for frame in stack[1:]:
        opener = frame.open.value if frame.open else "?"
        line = frame.open.line if frame.open else 0
        problems.append({"kind": "bracket", "line": line,
                         "message": f"не закрыта скобка '{opener}' (строка {line})", "fix_at": None})
    problems.sort(key=lambda p: p["line"])
    return problems


def _mark_value(frame):
    frame.state = "after_value"


_JS_SCRIPT_TYPES = {"", "module", "text/javascript", "application/javascript", "text/ecmascript",
                    "application/ecmascript", "text/jscript"}
_JSON_SCRIPT_TYPES = {"application/json", "application/ld+json", "importmap", "speculationrules"}
_SCRIPT_RE = re.compile(r"<script\b([^>]*)>([\s\S]*?)<\/script\s*>", re.I)
_ATTR_RE = re.compile(r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?""")
_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")


def _script_attrs(raw):
    attrs = {}
    for m in _ATTR_RE.finditer(raw):
        value = m.group(2) if m.group(2) is not None else m.group(3) if m.group(3) is not None else m.group(4)
        attrs[m.group(1).lower()] = "" if value is None else value
    return attrs


def _line_of(src, pos):
    return src.count("\n", 0, pos) + 1


def analyze_html_scripts(html):
    """Проблемы inline-скриптов HTML: JS-блоки и JSON-блоки данных. Возвращает список dict."""
    problems = []
    masked = _HTML_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), html)
    for m in _SCRIPT_RE.finditer(masked):
        attrs = _script_attrs(m.group(1))
        if "src" in attrs:
            continue
        body = html[m.start(2):m.end(2)]
        if not body.strip():
            continue
        script_type = attrs.get("type", "").strip().lower().split(";")[0].strip()
        base_line = _line_of(html, m.start(2)) - 1
        if script_type in _JSON_SCRIPT_TYPES:
            try:
                json.loads(body)
            except ValueError as error:
                problems.append({"kind": "json", "line": base_line + getattr(error, "lineno", 1),
                                 "message": f"некорректный JSON в <script type=\"{script_type}\">", "fix_at": None,
                                 "offset": 0, "script_start": m.start(2)})
            continue
        if script_type not in _JS_SCRIPT_TYPES:
            continue
        for problem in analyze_js(body):
            item = dict(problem)
            item["line"] = base_line + problem["line"]
            item["message"] = item["message"].replace(f"(строка {problem['line']})", f"(строка {item['line']})")
            item["message"] = item["message"].replace(f"из строки {problem['line']}", f"из строки {item['line']}")
            item["script_start"] = m.start(2)
            problems.append(item)
    return problems


def _is_js_file(name):
    return name.lower().endswith((".js", ".mjs"))


def _is_html_file(name):
    return name.lower().endswith((".html", ".htm"))


def analyze_site_file(name, content):
    if _is_js_file(name):
        return analyze_js(content or "")
    if _is_html_file(name):
        return analyze_html_scripts(content or "")
    return []


def js_structure_is_valid(source, name="file.js"):
    """True, если JS-файл или inline-скрипты HTML-файла не содержат ошибок скобок и запятых."""
    return not analyze_site_file(name, source)


def check_js_syntax(name, content):
    """Понятное описание ошибок синтаксиса JS в файле или пустая строка."""
    problems = analyze_site_file(name, content)
    if not problems:
        return ""
    parts = []
    for p in problems[:3]:
        parts.append(f"{p['message']}")
    more = f" и ещё ошибок: {len(problems) - 3}" if len(problems) > 3 else ""
    return f"В файле {name} нарушен синтаксис JavaScript: " + "; ".join(parts) + more + "."


def _fix_js_source(src):
    problems = analyze_js(src)
    spots = sorted({p["fix_at"] for p in problems if p.get("fix_at") is not None}, reverse=True)
    if not spots:
        return src, 0
    fixed = src
    for pos in spots:
        fixed = fixed[:pos] + "," + fixed[pos:]
    return fixed, len(spots)


def autofix_js_missing_commas(name, content):
    """Точечно вставляет однозначно пропущенные запятые ('}' или ']' перед '{') и перепроверяет результат.

    Возвращает (содержимое, число вставленных запятых). Если после исправления остаются ошибки,
    возвращается частично исправленное содержимое, а оставшиеся ошибки ловит проверка.
    """
    content = content or ""
    if _is_js_file(name):
        fixed, count = _fix_js_source(content)
        if count and len(analyze_js(fixed)) < len(analyze_js(content)):
            return fixed, count
        return content, 0
    if _is_html_file(name):
        masked = _HTML_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), content)
        pieces = []
        last = 0
        total = 0
        for m in _SCRIPT_RE.finditer(masked):
            attrs = _script_attrs(m.group(1))
            if "src" in attrs:
                continue
            script_type = attrs.get("type", "").strip().lower().split(";")[0].strip()
            if script_type not in _JS_SCRIPT_TYPES:
                continue
            body = content[m.start(2):m.end(2)]
            fixed, count = _fix_js_source(body)
            if count and len(analyze_js(fixed)) < len(analyze_js(body)):
                pieces.append(content[last:m.start(2)])
                pieces.append(fixed)
                last = m.end(2)
                total += count
        if not total:
            return content, 0
        pieces.append(content[last:])
        return "".join(pieces), total
    return content, 0


def autofix_site_files(files):
    """Применяет безопасный авто-фикс запятых к JS/HTML файлам словаря. Возвращает (файлы, список имён)."""
    result = dict(files)
    fixed_names = []
    for name, content in files.items():
        if isinstance(content, str) and (_is_js_file(name) or _is_html_file(name)):
            fixed, count = autofix_js_missing_commas(name, content)
            if count:
                result[name] = fixed
                fixed_names.append(name)
    return result, fixed_names


def js_syntax_problems(files, changed_files=None, base_files=None):
    """Ошибки синтаксиса JS в изменённых файлах.

    Если такой же дефект уже был в исходной версии файла и правка его не добавила,
    он не считается ошибкой этой правки.
    """
    found = []
    names = list(changed_files) if changed_files is not None else list(files)
    for name in names:
        if not (_is_js_file(name) or _is_html_file(name)):
            continue
        problems = analyze_site_file(name, files.get(name, ""))
        if not problems:
            continue
        if base_files is not None and name in base_files:
            before = analyze_site_file(name, base_files.get(name) or "")
            before_keys = [(p["kind"], p["message"].split("(строка")[0]) for p in before]
            new_problems = []
            for p in problems:
                key = (p["kind"], p["message"].split("(строка")[0])
                if key in before_keys:
                    before_keys.remove(key)
                    continue
                new_problems.append(p)
            problems = new_problems
        if problems:
            found.append((name, problems))
    return found


def js_syntax_error_text(found):
    parts = []
    for name, problems in found:
        details = "; ".join(p["message"] for p in problems[:3])
        parts.append(f"{name}: {details}")
    return (
        "Нарушен синтаксис JavaScript — " + ". ".join(parts)
        + ". Между элементами массивов и свойствами объектов нужны запятые, а скобки (), [] и {} должны быть парными."
    )
