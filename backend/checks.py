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


def _price_values(source: str):
    prices = re.findall(r"<[^>]+\bclass\s*=\s*['\"][^'\"]*\bprice\b[^'\"]*['\"][^>]*>\s*(\d+(?:[.,]\d+)?)", source, re.I)
    order = re.findall(r"\bdata-price\s*=\s*['\"](\d+(?:[.,]\d+)?)['\"]", source, re.I)
    return [[float(value.replace(",", ".")) for value in group] for group in (prices, order)]


def _catalog_cards(source: str):
    for match in re.finditer(r"<article\b[^>]*>[\s\S]*?</article\s*>", source, re.I):
        card = match[0]
        heading = re.search(r"<h[1-6]\b[^>]*>([\s\S]*?)</h[1-6]\s*>", card, re.I)
        if heading:
            title = unescape(re.sub(r"<[^>]+>", "", heading[1]))
            yield " ".join(title.casefold().split()), card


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
    price_target = re.search(r"\bцен[уыа]\s+([^!\n]{1,90}?)\s+на\s+[-−–]?\d", original_request, re.I)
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
