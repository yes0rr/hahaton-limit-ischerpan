import re
from typing import Any

from .sandbox import PRIMARY_SITE_SLUG, get_site_allowed_files


def evaluate_handover_gate(task: dict[str, Any]) -> dict[str, Any]:
    """
    Реализует handover_rule из task_template.json:
    Передать агенту можно, только если заполнены все обязательные поля,
    acceptance_checks содержит хотя бы один непустой критерий,
    unresolved_critical_questions пуст и человек явно подтвердил карточку.
    """
    reasons: list[str] = []

    if task.get("out_of_scope_warning"):
        reasons.append(str(task["out_of_scope_warning"]))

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

    checks = [
        c.strip() for c in (task.get("acceptance_checks") or []) if str(c).strip()
    ]
    if not checks:
        reasons.append("Добавьте хотя бы один критерий приёмки.")

    unresolved = [
        q.strip()
        for q in (task.get("unresolved_critical_questions") or [])
        if str(q).strip()
    ]
    if unresolved:
        reasons.append(
            f"Остались нерешённые критические вопросы ({len(unresolved)} шт.) — уточните у заказчика и закройте их."
        )

    if not task.get("human_confirmed"):
        reasons.append(
            "Нет явного подтверждения человека (поставьте галочку «Подтверждаю задачу»)."
        )

    return {
        "can_handover": len(reasons) == 0,
        "reasons": reasons,
    }


def run_auto_checks(
    task: dict[str, Any],
    base_files: dict[str, str],
    proposed_files: dict[str, str],
    changed_files: list[str],
    out_of_scope_files: list[str],
) -> list[dict[str, Any]]:
    """
    Автоматические проверки критериев приёмки (отображаются отдельно от ручных отметок человека).
    """
    results: list[dict[str, Any]] = []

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
    all_allowed = all(f in allowed_set for f in proposed_files)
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
    if "index.html" in changed_files:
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

    if "lesson.html" in changed_files:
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
        if (
            f"«{q}» на" in combined_req
            or f'"{q}" на' in combined_req
            or f"опечатка: «{q}»" in task.get("source_message", "")
        ):
            continue
        if q in all_new_text:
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
    for f in changed_files:
        if f.endswith(".html"):
            txt = proposed_files.get(f, "")
            if (
                "<html" not in txt.lower()
                or "</html>" not in txt.lower()
                or "<body" not in txt.lower()
            ):
                broken_html.append(f)
    if any(f.endswith(".html") for f in changed_files):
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

    return results
