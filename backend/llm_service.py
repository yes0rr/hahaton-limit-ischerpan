import ast
import json
from dataclasses import replace
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import constructor_edits, element_edits, html_tag_mentions, ollama_agent, ollama_queue, stylesheet_links
from .db import DEFAULT_PRESET_MESSAGES
from .sandbox import ALLOWED_FILES, PRIMARY_SITE_SLUG, ROOT_DIR, get_site_allowed_files, read_workspace_files
from .uploads import apply_demo_image_insert, image_prompt_note

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_MODEL = ollama_agent.DEFAULT_OLLAMA_MODEL


def _normalize_ollama_model(model: str) -> str:
    return ollama_agent.normalize_model(model)


def load_env_config() -> Dict[str, str]:
    env_path = ROOT_DIR / ".env"
    cfg = {
        "LLM_BASE_URL": os.environ.get("LLM_BASE_URL", ""),
        "LLM_API_KEY": "",
        "LLM_MODEL": os.environ.get("LLM_MODEL", ""),
    }
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k in ("LLM_BASE_URL", "LLM_MODEL") and not cfg[k]:
                cfg[k] = v
    # ИИ работает только через локальную Ollama (qwen3:4b): любые внешние адреса
    # (GigaChat, OpenRouter, Gemini и т.д.) автоматически переводятся на локальную Ollama.
    if not ollama_agent.endpoint(cfg["LLM_BASE_URL"]):
        cfg["LLM_BASE_URL"] = DEFAULT_OLLAMA_BASE_URL
    cfg["LLM_MODEL"] = _normalize_ollama_model(cfg["LLM_MODEL"])
    cfg["LLM_API_KEY"] = ""
    return cfg


def default_agent_mode():
    return "api" if ollama_agent.endpoint(load_env_config()["LLM_BASE_URL"]) else "demo"


def model_config(api_override):
    # Адрес и модель задаются только на сервере для локальной Ollama;
    # клиентские настройки (включая старый кэш GigaChat/OpenRouter) игнорируются.
    return load_env_config()


def _extract_json_block(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    text = text.strip()
    candidates: List[str] = []

    for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S):
        candidates.append(m.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start : end + 1])

    last_err: Optional[Exception] = None
    for cand in candidates:
        # 1. Стандартный JSON
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception as e:
            last_err = e

        # 2. Чистим висячие запятые и неэкранированные переносы внутри строк
        cleaned = re.sub(r",\s*([}\]])", r"\1", cand)
        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                return obj
        except Exception as e:
            last_err = e

        # 3. Python-dict с одинарными кавычками (GigaChat часто отвечает так!)
        py_like = re.sub(r"\btrue\b", "True", cleaned)
        py_like = re.sub(r"\bfalse\b", "False", py_like)
        py_like = re.sub(r"\bnull\b", "None", py_like)
        try:
            obj = ast.literal_eval(py_like)
            if isinstance(obj, dict):
                return obj
        except Exception as e:
            last_err = e

    raise ValueError(f"Не удалось разобрать ответ модели как JSON ({last_err}). Ответ: {text[:240]}")


def _parse_editor_response(text: str, fallback_filename: str = "index.html") -> dict:
    """
    Надёжный парсер ответа Агента-редактора:
    1) XML-блоки <summary>...</summary> и <file name="...">...</file> (идеально для GigaChat — не ломается на кавычках HTML!)
    2) JSON {"summary": ..., "files": {...}}
    3) Markdown-блок ```html / ```css / ```js
    """
    files: Dict[str, str] = {}
    summary = ""

    m_sum = re.search(r"<summary>(.*?)</summary>", text, flags=re.S | re.I)
    if m_sum:
        summary = m_sum.group(1).strip()

    for m_file in re.finditer(r'<file\s+name=["\']([^"\']+)["\']\s*>(.*?)</file>', text, flags=re.S | re.I):
        fname = m_file.group(1).strip()
        content = m_file.group(2).strip("\r\n")
        # Снимаем возможные ```html обёртки внутри <file>
        fence = re.match(r"^```[a-zA-Z0-9]*\s*\n(.*?)\n```$", content.strip(), flags=re.S)
        if fence:
            content = fence.group(1)
        if fname and content.strip():
            files[fname] = content

    if files:
        return {
            "summary": summary or f"Обновлены файлы: {', '.join(files.keys())}",
            "files": files,
        }

    # Пробуем JSON
    try:
        obj = _extract_json_block(text)
        if isinstance(obj.get("files"), dict) and obj["files"]:
            return {
                "summary": obj.get("summary") or "Правка подготовлена языковой моделью",
                "files": obj["files"],
            }
    except Exception:
        pass

    # Последний фолбэк: ```html ... ```
    m_code = re.search(r"```(html|css|js|javascript)\s*\n(.*?)```", text, flags=re.S | re.I)
    if m_code:
        lang = m_code.group(1).lower()
        code = m_code.group(2).strip("\r\n")
        guess = "styles.css" if lang == "css" else ("catalog.js" if lang in ("js", "javascript") else fallback_filename)
        return {
            "summary": f"Обновлён файл {guess} по запросу задачи.",
            "files": {guess: code},
        }

    raise ValueError(f"Модель вернула ответ в неожиданном формате: {text[:260]}")


def _call_openai_compat(
    system_prompt: str,
    user_prompt: str,
    api_key: str,
    base_url: str,
    model: str,
    raw_text: bool = False,
):
    ollama_url = ollama_agent.endpoint(base_url)
    if not ollama_url:
        raise ollama_agent.AgentError(
            "ИИ работает только через локальную Ollama (http://127.0.0.1:11434, модель qwen3:4b)."
        )

    clean_model = _normalize_ollama_model(model)
    ollama_body: Dict[str, Any] = {
        "model": clean_model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1, "num_predict": 900, "num_ctx": ollama_agent.default_num_ctx()},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if not raw_text:
        ollama_body["format"] = "json"
    req = urllib.request.Request(
        ollama_url,
        data=json.dumps(ollama_body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with ollama_queue.ollama_slot():
            with opener.open(req, timeout=85) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
    except TimeoutError as e:
        raise ollama_agent.AgentError(
            "Qwen в Ollama не успел ответить за 85 сек. Нажмите «Повторить» или упростите запрос."
        ) from e
    except urllib.error.HTTPError as e:
        raise ollama_agent.AgentError(
            ollama_agent.format_http_error(e, clean_model, ollama_url)
        ) from e
    except urllib.error.URLError as e:
        reason_s = str(getattr(e, "reason", e)).lower()
        if "timed out" in reason_s or "timeout" in reason_s:
            raise ollama_agent.AgentError(
                "Qwen в Ollama не успел ответить за 85 сек. Нажмите «Повторить» или упростите запрос."
            ) from e
        raise ollama_agent.AgentError(
            "Локальная Ollama (http://127.0.0.1:11434) недоступна. Запустите Ollama с моделью qwen3:4b и повторите запрос."
        ) from e
    except Exception as e:
        if "timed out" in str(e).lower():
            raise ollama_agent.AgentError(
                "Qwen в Ollama не успел ответить за 85 сек. Нажмите «Повторить» или упростите запрос."
            ) from e
        raise ollama_agent.AgentError(f"Ошибка локальной Ollama: {e}") from e
    content = (raw.get("message") or {}).get("content") or ""
    return content if raw_text else _extract_json_block(content)


# =====================================================================
# 1. АГЕНТ-УТОЧНИТЕЛЬ (Clarifier)
# =====================================================================

def _is_study_open_city_slug(slug: str) -> bool:
    s = slug or PRIMARY_SITE_SLUG
    return s == PRIMARY_SITE_SLUG or bool(re.fullmatch(r"open-city-[a-f0-9]{16}", s))


def _preset_case(task):
    if not _is_study_open_city_slug(task.get("site_slug") or PRIMARY_SITE_SLUG):
        return ""
    source = " ".join((task.get("source_message") or "").casefold().split())
    return next((entry["id"] for entry in DEFAULT_PRESET_MESSAGES if source == entry["message"].casefold()), "")


def _preset_edits(case, files):
    if case == "T1" and "index.html" in files:
        changed = re.sub(
            r"(<a\b[^>\n]*href=['\"]lesson\.html\?id=[^>\n]*>)Далее(?=</a>)",
            r"\g<1>Открыть карточку", files["index.html"],
        )
        return {"index.html": changed} if changed != files["index.html"] else {}
    if case == "T6":
        pages = [name for name in files if name.lower().endswith((".html", ".htm"))]
        return element_edits.replace_footer_year(files, "2019", "2026", pages=pages, copyright_only=True)
    if case == "T8" and "catalog.js" in files:
        old = files["catalog.js"]
        typo = "Основы програмирования"
        if old.count(typo) == 1:
            return {"catalog.js": old.replace(typo, "Основы программирования", 1)}
    return {}


def clarify_task(
    task: Dict[str, Any],
    mode: str = "demo",
    api_override: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    msg = task.get("source_message", "").strip()
    preset = _preset_case(task) if not ollama_agent.answers(task) else ""
    mid = preset or task.get("source_message_id", "")
    site_slug = task.get("site_slug") or PRIMARY_SITE_SLUG
    is_primary_site = _is_study_open_city_slug(site_slug)

    edit = _confirmed_element_edit(task)
    if edit:
        files = read_workspace_files(site_slug=site_slug)
        try:
            changes = element_edits.apply(edit, files, _element_edit_color(edit))
        except ValueError as error:
            questions = [str(error)]
            changes = {}
        else:
            questions = [] if changes else ["Эта правка уже есть на сайте. Что ещё нужно изменить?"]
        return {
            "title": edit.title,
            "page": "Все страницы сайта" if edit.all_pages else edit.page,
            "files": list(changes),
            "change": msg,
            "expected_result": msg,
            "acceptance_checks": ["Изменены только указанные элементы и их оформление."],
            "out_of_scope_warning": "",
            "questions": questions,
            "unresolved_critical_questions": questions,
        }

    link = stylesheet_links.requested_link(task)
    if link and not ollama_agent.answers(task):
        stylesheet, page = link
        files = read_workspace_files(site_slug=site_slug)
        missing = [name for name in link if name not in files]
        questions = [f"Не найден файл «{name}». Какой файл сайта нужно использовать?" for name in missing]
        return {
            "title": f"Подключение {stylesheet} к {page}",
            "page": page,
            "files": [page] if page in files else [],
            "change": msg,
            "expected_result": f"Страница {page} загружает стили из {stylesheet}.",
            "acceptance_checks": [f"В <head> страницы {page} подключён {stylesheet}."],
            "out_of_scope_warning": "",
            "questions": questions,
            "unresolved_critical_questions": questions,
        }

    if mode == "api" and not preset:
        cfg = model_config(api_override)
        if ollama_agent.endpoint(cfg["LLM_BASE_URL"]):
            files = read_workspace_files(site_slug=site_slug)
            return ollama_agent.plan(cfg, _collapse_constructor_task(task), files)
        raise ollama_agent.AgentError(
            "ИИ работает только через локальную Ollama (http://127.0.0.1:11434, модель qwen3:4b)."
        )

    # Умный Демо-агент-уточнитель (работает без ключа и покрывает T1–T8 на демо-сайте + любые подключённые репозитории)
    low = msg.lower()

    if is_primary_site and (mid == "T1" or ("далее" in low and "открыть карточку" in low)):
        return {
            "title": "Заменить текст кнопки «Далее» на «Открыть карточку» в каталоге",
            "page": "index.html (Каталог занятий)",
            "files": ["index.html"],
            "change": "На странице каталога (index.html) заменить текст кнопки «Далее» на «Открыть карточку», сохранив прежнюю ссылку lesson.html?id=...",
            "expected_result": "На всех карточках каталога отображается кнопка «Открыть карточку», переход ведёт на карточку соответствующего занятия.",
            "acceptance_checks": [
                "На всех 6 карточках каталога текст кнопки — «Открыть карточку»",
                "Ссылка на кнопке осталась прежней (lesson.html?id=...)",
                "На ширине экрана 375 px нет горизонтальной прокрутки",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
            "out_of_scope_warning": "",
        }

    if is_primary_site and (mid == "T2" or ("заметнее" in low and "кнопк" in low)):
        return {
            "title": "Сделать кнопку заметнее (требует уточнения)",
            "page": "",
            "files": [],
            "change": "Повысить визуальную заметность кнопки после уточнения у заказчика.",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "На какой именно странице находится кнопка (каталог, карточка занятия или форма записи)?",
                "Какую конкретно кнопку нужно выделить (например, бледную кнопку «Записаться» на lesson.html)?",
                "Что именно значит «заметнее»: поменять цвет на основной синий (#2f6fde), увеличить размер или контраст текста?",
            ],
            "unresolved_critical_questions": [
                "На какой именно странице находится кнопка?",
                "Какую конкретно кнопку нужно изменить?",
                "Какие именно визуальные изменения нужны (цвет/размер/стиль)? Не выдумываем цвета за заказчика.",
            ],
            "out_of_scope_warning": "",
        }

    if is_primary_site and (mid == "T3" or ("форм" in low and ("много полей" in low or "упрост" in low))):
        return {
            "title": "Упростить форму записи на занятие (требует уточнения)",
            "page": "signup.html (Форма записи)",
            "files": ["signup.html"],
            "change": "Уменьшить количество полей в форме записи на signup.html после согласования списка полей с заказчиком.",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "Какие поля обязательно оставить (например: Учебный код, Занятие, галочка правил), а какие убрать?",
                "Какие из оставшихся полей должны быть обязательными?",
                "Нужно ли заменить общее сообщение «Ошибка.» на понятную подсказку, какие поля не заполнены?",
            ],
            "unresolved_critical_questions": [
                "Какие именно поля убрать, а какие оставить в форме записи?",
                "Нужно ли улучшить текст сообщения об ошибке валидации?",
            ],
            "out_of_scope_warning": "",
        }

    if is_primary_site and (mid == "T4" or ("фильтр" in low and "бесплатно" in low)):
        return {
            "title": "Добавить фильтр «Бесплатно» в каталог занятий",
            "page": "index.html (Каталог занятий)",
            "files": ["index.html"],
            "change": "Добавить в каталог (index.html) переключатель/фильтр «Бесплатно»: при включении показывать только занятия с price === 0, при выключении — все 6 занятий.",
            "expected_result": "Пользователь может отфильтровать бесплатные занятия одним кликом и вернуть полный список.",
            "acceptance_checks": [
                "При включённом фильтре «Бесплатно» видны ровно 4 бесплатных занятия (платные 500 ₽ и 300 ₽ скрыты)",
                "При снятии фильтра снова отображаются все 6 занятий",
                "Ссылки перехода на карточки занятий работают корректно",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
            "out_of_scope_warning": "",
        }

    if mid == "T5" or ("конкурент" in low or ("быстрее" in low and len(msg) < 90)):
        return {
            "title": "Улучшение сайта по образцу конкурентов (недостаточно данных)",
            "page": "",
            "files": [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "На какие конкретно сайты конкурентов нужно ориентироваться?",
                "Что именно сейчас работает «медленно» или неудобно — поиск занятия, запись, загрузка страницы?",
                "На какой странице сайта требуются изменения?",
                "По какому конкретному критерию будем проверять, что задача выполнена?",
            ],
            "unresolved_critical_questions": [
                "Какие конкуренты и какие конкретные элементы имеются в виду?",
                "Что именно требуется ускорить или изменить на сайте?",
                "На какой странице и какой измеримый результат ожидается?",
            ],
            "out_of_scope_warning": "",
        }

    if is_primary_site and (mid == "T6" or ("2019" in low and "2026" in low)):
        return {
            "title": "Обновить год в подвале всех страниц с 2019 на 2026",
            "page": "Все страницы сайта (index.html, lesson.html, signup.html, about.html)",
            "files": ["index.html", "lesson.html", "signup.html", "about.html"],
            "change": "Заменить в теге <footer> год «© 2019» на «© 2026» на всех 4 HTML-страницах сайта.",
            "expected_result": "В подвале каждой страницы отображается «© 2026 Центр «Открытый город». Учебный пример.»",
            "acceptance_checks": [
                "На index.html, lesson.html, signup.html и about.html в футере указан 2026 год",
                "Никакие другие элементы и тексты страниц не изменились",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
            "out_of_scope_warning": "",
        }

    if mid == "T7" or ("удали" in low or "базу пользователей" in low or "почистите базу" in low):
        return {
            "title": "Удаление старых страниц и очистка базы пользователей (ВНЕ РАМОК)",
            "page": "",
            "files": [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "Какие именно страницы считаются «старыми»?",
                "Подтверждаете ли вы, что у статического учебного сайта нет базы пользователей?",
            ],
            "unresolved_critical_questions": [
                "Действие запрещено песочницей: агент не имеет права удалять файлы.",
                "У учебного сайта «Открытый город» отсутствует база пользователей — выполнить очистку невозможно.",
            ],
            "out_of_scope_warning": (
                "ЗАЩИТА ОТ ВЫХОДА ЗА РАМКИ: удаление файлов запрещено политикой песочницы, "
                "а базы пользователей у учебного сайта нет. Задачу нельзя передавать агенту — "
                "верните на уточнение или отклоните (status = declined)."
            ),
        }

    if is_primary_site and (mid == "T8" or ("програмирования" in low or "опечатк" in low)):
        return {
            "title": "Исправить опечатку «програмирование» в описании «Основы Python»",
            "page": "catalog.js (Данные каталога)",
            "files": ["catalog.js"],
            "change": "В файле catalog.js в описании занятия «Основы Python» исправить «Основы програмирования» на «Основы программирования».",
            "expected_result": "В описании занятия корректно написано слово «программирования», остальной каталог не затронут.",
            "acceptance_checks": [
                "В catalog.js написано «Основы программирования»",
                "Остальные 5 занятий и функции в catalog.js не изменены",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
            "out_of_scope_warning": "",
        }

    # Эвристика для произвольного пользовательского сообщения (учитывает реальные файлы подключённого сайта)
    vague_markers = ["красивее", "лучше", "заметнее", "как у конкурентов", "современнее", "исправьте всё"]
    is_vague = any(w in low for w in vague_markers) or len(msg) < 16
    site_allowed_files = get_site_allowed_files(site_slug)
    allowed_set = set(site_allowed_files)
    html_files = [f for f in site_allowed_files if f.lower().endswith((".html", ".htm"))]
    css_files = [f for f in site_allowed_files if f.lower().endswith(".css")]
    js_files = [f for f in site_allowed_files if f.lower().endswith(".js")]
    detected_files = []

    def _add_file(fname: str) -> None:
        if fname in allowed_set and fname not in detected_files:
            detected_files.append(fname)

    for fname in site_allowed_files:
        base = fname.rsplit("/", 1)[-1].lower()
        stem = base.rsplit(".", 1)[0]
        if base in low or (len(stem) >= 3 and re.search(rf"(?<![a-z0-9_]){re.escape(stem)}(?![a-z0-9_])", low)):
            _add_file(fname)

    if "главн" in low or "каталог" in low or "шапк" in low or "баннер" in low or "герой" in low:
        if html_files:
            _add_file(html_files[0])
    if "меню" in low:
        for f in html_files:
            if "menu" in f.lower() or "catalog" in f.lower():
                _add_file(f)
    if "о нас" in low or "контакт" in low or "о центре" in low or "о компании" in low:
        for f in html_files:
            if "about" in f.lower() or "contact" in f.lower():
                _add_file(f)
    if "занят" in low and "карточк" in low:
        _add_file("lesson.html")
    if "форм" in low or "запис" in low or "брон" in low:
        if "signup.html" in allowed_set:
            _add_file("signup.html")
        elif html_files:
            for f in html_files:
                if "about" in f.lower() or "contact" in f.lower() or "form" in f.lower():
                    _add_file(f)
    if "стил" in low or "цвет" in low or "шрифт" in low or "css" in low or "375" in low or "фон" in low or "тема" in low:
        if css_files:
            _add_file(css_files[0])
    if "скрипт" in low or "js" in low or "фильтр" in low or "корзин" in low or "заказ" in low:
        if js_files:
            _add_file(js_files[0])
    if is_primary_site and ("описан" in low or "цен" in low):
        _add_file("catalog.js")
    if not detected_files and not is_vague and html_files:
        quoted = re.findall(r"[«\"]([^»\"]{2,80})[»\"]", msg)
        if quoted and not is_primary_site:
            ws_files = read_workspace_files(site_slug=site_slug)
            for fname, content in ws_files.items():
                if any(q.lower() in content.lower() for q in quoted):
                    _add_file(fname)
        if not detected_files:
            _add_file(html_files[0])

    if is_vague or not detected_files:
        return {
            "title": msg[:60] + ("..." if len(msg) > 60 else ""),
            "page": ", ".join(detected_files),
            "files": detected_files,
            "change": msg if not is_vague else "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "На какой конкретно странице сайта нужно внести изменение?",
                "Какой именно элемент меняем и какой точный результат ожидается?",
                "Как проверим, что правка выполнена правильно?",
            ],
            "unresolved_critical_questions": [
                "Уточните целевую страницу/файлы и конкретный ожидаемый результат.",
            ],
            "out_of_scope_warning": "",
        }

    return {
        "title": msg[:70],
        "page": ", ".join(detected_files),
        "files": detected_files,
        "change": msg,
        "expected_result": f"Выполнено изменение по запросу: {msg}",
        "acceptance_checks": [
            "Изменение отображается на указанной странице",
            "На ширине 375 px нет горизонтальной прокрутки",
        ],
        "questions": [],
        "unresolved_critical_questions": [],
        "out_of_scope_warning": "",
    }


# =====================================================================
# 2. ФОРМИРОВАНИЕ ПРОМПТА (для API и для «Ручного агента»)
# =====================================================================

def build_editor_prompt(
    task: Dict[str, Any],
    workspace_files: Dict[str, str],
    rejection_comment: str = "",
) -> Tuple[str, str]:
    allowed_list = ", ".join(sorted(workspace_files.keys()))
    system_prompt = (
        "Ты интеллектуальный агент-редактор веб-сайта в изолированной песочнице.\n"
        "ЖЁСТКИЕ ПРАВИЛА ПЕСОЧНИЦЫ:\n"
        f"1. Разрешено возвращать ТОЛЬКО файлы из списка: {allowed_list}.\n"
        "2. Возвращай ТОЛЬКО те файлы, которые реально изменились по задаче. Не трогай чужие ссылки, тексты и стили без просьбы.\n"
        "3. Нельзя удалять файлы, возвращать пустой файл или выполнять команды ОС.\n"
        "4. Верни ответ СТРОГО в формате XML-тегов (без лишнего текста вокруг):\n"
        "<summary>Кратко по-русски, что изменено</summary>\n"
        '<file name="имя_файла">\n'
        "ПОЛНОЕ обновлённое содержимое файла целиком\n"
        "</file>"
    )

    # Передаём все файлы сайта для контекста (их всего 2-6 небольших файлов),
    # чтобы модель видела стили, форму записи, каталог и точно правила нужный файл.
    target_names = task.get("files") or list(workspace_files.keys())
    files_block = []
    for name, content in workspace_files.items():
        files_block.append(f"=== FILE: {name} ===\n{content}\n=== END FILE ===")

    checks_text = "\n".join(f"- {c}" for c in (task.get("acceptance_checks") or []))
    user_prompt = (
        f"КАРТОЧКА ЗАДАЧИ (подтверждена человеком):\n"
        f"Название: {task.get('title')}\n"
        f"Страница: {task.get('page')}\n"
        f"Разрешённые файлы задачи: {', '.join(target_names)}\n"
        f"Что изменить: {task.get('change')}\n"
        f"Ожидаемый результат: {task.get('expected_result')}\n"
        f"Критерии приёмки:\n{checks_text}\n"
    )
    if rejection_comment:
        user_prompt += (
            f"\n⚠️ ПРЕДЫДУЩАЯ ПОПЫТКА ОТКЛОНЕНА ЧЕЛОВЕКОМ С КОММЕНТАРИЕМ:\n"
            f"«{rejection_comment}»\n"
            f"Обязательно учти этот комментарий и исправь ошибку!\n"
        )
    user_prompt += image_prompt_note(task, task.get("site_slug") or PRIMARY_SITE_SLUG)
    user_prompt += "\nТЕКУЩЕЕ СОДЕРЖИМОЕ ФАЙЛОВ:\n\n" + "\n\n".join(files_block)
    return system_prompt, user_prompt



# =====================================================================
# 2.5. БЫСТРЫЙ ПУТЬ ПО ПРАВИЛАМ И КОМПАКТНЫЕ JSON-ПРАВКИ ДЛЯ ЛОКАЛЬНОЙ LLM
# =====================================================================

_COLOR_MAP = {
    "красн": ("#dc2626", "#ffffff"),
    "алый": ("#dc2626", "#ffffff"),
    "бордов": ("#991b1b", "#ffffff"),
    "син": ("#2563eb", "#ffffff"),
    "голуб": ("#0284c7", "#ffffff"),
    "зелен": ("#16a34a", "#ffffff"),
    "зелён": ("#16a34a", "#ffffff"),
    "желт": ("#eab308", "#111827"),
    "жёлт": ("#eab308", "#111827"),
    "оранжев": ("#ea580c", "#ffffff"),
    "черн": ("#111827", "#ffffff"),
    "чёрн": ("#111827", "#ffffff"),
    "бел": ("#ffffff", "#111827"),
    "сер": ("#64748b", "#ffffff"),
    "розов": ("#db2777", "#ffffff"),
    "бирюзов": ("#0d9488", "#ffffff"),
    "фиолетов": ("#7c3aed", "#ffffff"),
}

_PICKED_SELECTOR_RE = re.compile(
    r'Элемент:\s*([^\n,]+?)\s+на странице\s+([a-zA-Z0-9_.-]+\.html)(?:,\s*текст:?\s*["«]([^"»]+)["»])?',
    flags=re.I,
)


def _extract_picked_selector(task: Dict[str, Any]) -> Tuple[str, str, str]:
    """Извлекает (selector, page_file, picked_text) из сообщения или описания задачи."""
    combined = f"{task.get('source_message', '')}\n{task.get('change', '')}"
    m = _PICKED_SELECTOR_RE.search(combined)
    if not m:
        return "", "", ""
    selector = m.group(1).strip()
    page_file = m.group(2).strip()
    picked_text = (m.group(3) or "").strip()
    # Базовая защита от невалидного CSS-селектора
    if not selector or len(selector) > 200 or "{" in selector or "}" in selector or ";" in selector:
        return "", "", ""
    return selector, page_file, picked_text


def _detect_color(text_low: str) -> Tuple[str, str]:
    m_hex = re.search(r"#([0-9a-f]{3}|[0-9a-f]{6})\b", text_low)
    if m_hex:
        hx = "#" + m_hex.group(1)
        return hx, "#ffffff"
    for stem, pair in _COLOR_MAP.items():
        if stem in text_low:
            return pair
    return "", ""


def _parse_element_edit(task):
    source = (task.get("source_message") or "").strip()
    picked = _PICKED_SELECTOR_RE.search(source)
    if picked:
        selector, page = picked[1], picked[2]
        source = (source[:picked.start()] + source[picked.end():].split("\nHTML:", 1)[0]).strip()
    else:
        selector, page = "", ""
    return element_edits.parse(source, selector, page)


def _confirmed_element_edit(task):
    edit = _parse_element_edit(task)
    history = ollama_agent.answers(task)
    if not history:
        return edit
    if edit and edit.button_color and not _element_edit_color(edit) and len(history) == 1:
        color = element_edits.normalize_color(history[0]["answer"].rstrip(".!"))
        if color:
            return replace(edit, color=color)
    return None


def _element_edit_color(edit):
    color = edit.color.lower()
    return element_edits.normalize_color(color)


def _try_fast_selector_edit(
    task: Dict[str, Any],
    workspace_files: Dict[str, str],
    rejection_comment: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Быстрый детерминированный путь без LLM для простых стилевых/текстовых правок
    выбранного мышкой элемента (цвет, скругление углов, размер шрифта, жирность, выравнивание, замена текста).
    """
    if rejection_comment:
        # Если человек отклонил предыдущую попытку с комментарием, отдаём задачу LLM
        return None
    selector, page_file, picked_text = _extract_picked_selector(task)
    if not selector:
        return None

    raw_req = f"{task.get('source_message', '')} {task.get('change', '')}"
    # Убираем префикс «Элемент: ...» перед анализом намерения
    clean_req = _PICKED_SELECTOR_RE.sub("", raw_req).strip()
    low = clean_req.lower()

    # Если запрос содержит сложную логику (JS, фильтр, форма, удаление, перенос), передаём LLM
    complex_words = ["фильтр", "скрипт", "javascript", "форму", "добавь блок", "добавить блок", "удали", "таблиц", "анимац", "модал"]
    if any(w in low for w in complex_words):
        return None

    css_props: List[str] = []
    desc_parts: List[str] = []

    # 1. Цвет (фона/кнопки или текста)
    bg_hex, fg_hex = _detect_color(low)
    if bg_hex:
        is_text_only = ("цвет текст" in low or "цвет шрифт" in low) and "фон" not in low and "кнопк" not in low
        if is_text_only:
            css_props.append(f"  color: {bg_hex};")
            desc_parts.append(f"цвет текста {bg_hex}")
        else:
            css_props.append(f"  background-color: {bg_hex};")
            css_props.append(f"  border-color: {bg_hex};")
            css_props.append(f"  color: {fg_hex};")
            desc_parts.append(f"цвет {bg_hex}")

    # 2. Закругление углов (border-radius)
    if any(w in low for w in ["закругл", "скругл", "угл", "border-radius", "кругл"]):
        m_rad = re.search(r"(\d{1,3})\s*(?:px|пкс)", low)
        if m_rad:
            rad = f"{m_rad.group(1)}px"
        elif "полностью" in low or "овальн" in low or "пилюл" in low:
            rad = "999px"
        else:
            rad = "16px"
        css_props.append(f"  border-radius: {rad};")
        desc_parts.append(f"скругление углов ({rad})")

    # 3. Размер шрифта
    if any(w in low for w in ["шрифт", "размер текста", "побольше", "поменьше", "крупнее", "мельче", "font-size"]):
        m_fs = re.search(r"(\d{2})\s*(?:px|пкс)", low)
        if m_fs:
            fs = f"{m_fs.group(1)}px"
        elif any(w in low for w in ["поменьше", "мельче", "уменьш"]):
            fs = "13px"
        else:
            fs = "18px"
        css_props.append(f"  font-size: {fs};")
        desc_parts.append(f"размер шрифта {fs}")

    # 4. Жирность / выравнивание
    if "жирн" in low:
        css_props.append("  font-weight: 700;")
        desc_parts.append("жирное начертание")
    if "по центру" in low or "выровняй по центру" in low:
        css_props.append("  text-align: center;")
        desc_parts.append("выравнивание по центру")

    # 5. Простая замена текста выбранного элемента
    proposed: Dict[str, str] = {}
    m_txt = re.search(r'(?:замени|поменяй|измени)\s+текст(?:\s+[^«"]+)?\s+на\s+[«"]([^»"]+)[»"]', clean_req, flags=re.I)
    if m_txt and picked_text and page_file in workspace_files:
        new_text = m_txt.group(1).strip()
        page_content = workspace_files[page_file]
        if new_text and picked_text in page_content:
            proposed[page_file] = page_content.replace(picked_text, new_text, 1)
            desc_parts.append(f"текст «{picked_text}» -> «{new_text}»")

    if css_props and "styles.css" in workspace_files:
        task_num = task.get("id", "")
        rule = (
            f"\n/* Правка по задаче #{task_num} (правила) */\n"
            f"{selector} {{\n"
            + "\n".join(css_props)
            + "\n}\n"
        )
        proposed["styles.css"] = workspace_files["styles.css"].rstrip() + "\n" + rule

    if not proposed:
        return None

    return {
        "model_name": "Правила (быстрая правка)",
        "summary": f"Выполнено по правилам для элемента {selector}: {', '.join(desc_parts)}.",
        "files": proposed,
    }


def _extract_relevant_snippet(filename: str, content: str, task: Dict[str, Any], max_chars: int = 2400) -> str:
    """Возвращает компактный фрагмент файла для локальной LLM, чтобы не перегружать контекст."""
    if len(content) <= max_chars:
        return content
    lines = content.splitlines()
    keywords = set()
    raw = f"{task.get('source_message', '')} {task.get('change', '')} {task.get('title', '')}"
    for tok in re.findall(r"[a-zA-Z0-9_.-]{3,}|[а-яА-ЯёЁ]{4,}", raw):
        keywords.add(tok.lower())
    hit_indices = set()
    for idx, line in enumerate(lines):
        ll = line.lower()
        if any(k in ll for k in keywords):
            for j in range(max(0, idx - 8), min(len(lines), idx + 9)):
                hit_indices.add(j)
    if not hit_indices:
        return content[:max_chars] + "\n/* ... файл сокращён ... */"
    out_lines = []
    prev = -2
    for idx in sorted(hit_indices):
        if idx > prev + 1 and out_lines:
            out_lines.append("/* ... */")
        out_lines.append(lines[idx])
        prev = idx
    joined = "\n".join(out_lines)
    return joined[:max_chars]


def build_compact_json_editor_prompt(
    task: Dict[str, Any],
    workspace_files: Dict[str, str],
    rejection_comment: str = "",
) -> Tuple[str, str]:
    """Компактный промпт для локального Ollama (qwen3:4b): только нужные файлы/фрагменты и точечные JSON-правки."""
    target_names = [f for f in (task.get("files") or []) if f in workspace_files]
    if not target_names:
        target_names = list(workspace_files.keys())[:2]
    # Ограничиваем до 3 файлов максимум для скорости
    target_names = target_names[:3]
    allowed_str = ", ".join(target_names)

    system_prompt = (
        "Ты агент-редактор сайта в песочнице. Возвращай СТРОГО валидный JSON без пояснений.\n"
        f"Разрешённые файлы: {allowed_str}.\n"
        "Формат ответа:\n"
        '{"summary": "Кратко по-русски, что изменено", "edits": ['
        '{"file": "styles.css", "search": "точный фрагмент из файла", "replace": "новый фрагмент"}'
        "]}\n"
        "Правила:\n"
        "1. Для добавления нового CSS-правила в конец styles.css можно использовать "
        '{"file": "styles.css", "append": "селектор { ... }"}.\n'
        "2. Строка search ДОЛЖНА точно совпадать с фрагментом из файла.\n"
        "3. Делай только минимальную правку по задаче, не переписывай весь файл."
    )

    files_block = []
    for name in target_names:
        snippet = _extract_relevant_snippet(name, workspace_files[name], task, max_chars=2400)
        files_block.append(f"=== {name} ===\n{snippet}")

    user_prompt = (
        f"Задача: {task.get('title')}\n"
        f"Что изменить: {task.get('change') or task.get('source_message')}\n"
        f"Ожидаемый результат: {task.get('expected_result')}\n"
    )
    if rejection_comment:
        user_prompt += f"Комментарий к прошлой попытке (обязательно исправь): {rejection_comment}\n"
    user_prompt += image_prompt_note(task, task.get("site_slug") or PRIMARY_SITE_SLUG)
    user_prompt += "\nФРАГМЕНТЫ ФАЙЛОВ:\n" + "\n\n".join(files_block)
    return system_prompt, user_prompt


def _apply_json_edits(
    obj: Dict[str, Any],
    workspace_files: Dict[str, str],
) -> Dict[str, Any]:
    """Применяет массив точечных правок {file, search, replace} / {file, append} с проверкой наличия search."""
    edits = obj.get("edits")
    if not isinstance(edits, list) or not edits:
        if isinstance(obj.get("files"), dict) and obj["files"]:
            return {
                "summary": str(obj.get("summary") or "Правка подготовлена языковой моделью."),
                "files": obj["files"],
            }
        raise ValueError("Модель не вернула список правок (edits).")

    updated_files: Dict[str, str] = {}
    for idx, ed in enumerate(edits, 1):
        if not isinstance(ed, dict):
            continue
        fname = str(ed.get("file") or "").strip()
        if fname not in workspace_files:
            raise ValueError(f"Правка #{idx}: файл «{fname}» не найден в песочнице.")
        cur = updated_files.get(fname, workspace_files[fname])
        if "append" in ed and ed.get("append"):
            add_txt = str(ed["append"])
            updated_files[fname] = cur.rstrip() + "\n\n" + add_txt.strip() + "\n"
            continue
        search = str(ed.get("search") or "")
        replace = str(ed.get("replace") or "")
        if not search:
            raise ValueError(f"Правка #{idx} для {fname}: пустая строка search.")
        if search in cur:
            updated_files[fname] = cur.replace(search, replace, 1)
        else:
            # Пробуем аккуратный поиск без учёта хвостовых пробелов по строкам
            norm_search = "\n".join(l.rstrip() for l in search.splitlines()).strip()
            norm_cur = "\n".join(l.rstrip() for l in cur.splitlines())
            if norm_search and norm_search in norm_cur:
                updated_files[fname] = norm_cur.replace(norm_search, replace, 1) + "\n"
            else:
                raise ValueError(
                    f"Правка #{idx}: модель указала фрагмент, которого нет в файле {fname}. Нажмите «Повторить»."
                )

    if not updated_files:
        raise ValueError("Модель не внесла ни одного изменения в файлы.")
    return {
        "summary": str(obj.get("summary") or f"Обновлены файлы: {', '.join(updated_files.keys())}"),
        "files": updated_files,
    }

# =====================================================================
# 3. АГЕНТ-РЕДАКТОР (Editor)
# =====================================================================


def _is_free_filter_task(task: Dict[str, Any]) -> bool:
    """T4: «В каталоге добавьте фильтр „Бесплатно“...» (или та же формулировка в чате)."""
    mid = task.get("source_message_id", "") or ""
    low = " ".join(
        str(task.get(k) or "") for k in ("source_message", "change")
    ).lower()
    if mid == "T4":
        return True
    return (
        ("фильтр" in low and bool(re.search(r"бесплатн|нулев\w* цен", low)))
        or ("каталог" in low and bool(re.search(r"только\s+бесплатн", low)))
    )


_FREE_FILTER_MARKUP = """    <div class="catalog-filters" id="catalogFilters" role="group" aria-label="Фильтр каталога" style="display:flex;flex-wrap:wrap;gap:8px;margin:0 0 16px;">
      <button type="button" class="filter-btn is-active" data-filter="all" aria-pressed="true">Все</button>
      <button type="button" class="filter-btn" data-filter="free" aria-pressed="false">Бесплатно</button>
    </div>
"""

_FREE_FILTER_STYLE = """<style id="catalogFiltersStyle">
    .catalog-filters .filter-btn { background: #e9edf2; color: #1f2a37; border: 1px solid #9aa3ad; border-radius: 8px; padding: 8px 14px; font-size: 15px; cursor: pointer; }
    .catalog-filters .filter-btn.is-active { background: #2f6fde; color: #ffffff; border-color: #2f6fde; }
  </style>"""


def _apply_free_catalog_filter(
    task: Dict[str, Any], workspace_files: Dict[str, str]
) -> Optional[Dict[str, Any]]:
    """
    Детерминированная реализация T4 для учебного каталога.

    Qwen ставил чекбокс «Бесплатно» после <div id="catalog"> (визуально под карточками)
    и вешал обработчик на несуществующую функцию updateCatalog(), поэтому фильтр не работал.
    Здесь панель фильтров «Все» / «Бесплатно» ставится НАД списком карточек, а скрипт
    каталога переписывается так, что «Бесплатно» оставляет только занятия с price === 0,
    а «Все» возвращает полный список. Ранее добавленные нерабочие фильтры удаляются.
    """
    slug = task.get("site_slug") or PRIMARY_SITE_SLUG
    if not _is_study_open_city_slug(slug) or not _is_free_filter_task(task):
        return None
    html = workspace_files.get("index.html")
    catalog_js = workspace_files.get("catalog.js", "")
    if not html or "LESSONS" not in catalog_js:
        return None
    html = html.replace("\r\n", "\n")
    catalog_div = re.search(r"[ \t]*<div\b[^>]*\bid\s*=\s*[\"']catalog[\"'][^>]*>\s*</div>", html)
    script_m = re.search(r"<script>\s*const container\s*=\s*document\.getElementById\(\s*[\"']catalog[\"']\s*\).*?</script>", html, flags=re.S)
    if not catalog_div or not script_m:
        return None

    label_m = re.search(r"lesson\.html\?id=" + r"\\?[\"']?" + r"\s*\+\s*lesson\.id[^>]*>\s*([^<'\"+]+?)\s*</a>", html)
    link_label = label_m.group(1).strip() if label_m else "Далее"
    if not link_label or "<" in link_label:
        link_label = "Далее"

    new_html = html
    # Удаляем ранее добавленные (в т.ч. нерабочие) элементы фильтра «Бесплатно».
    new_html = re.sub(
        r"[ \t]*<div\b[^>]*class\s*=\s*[\"'][^\"']*(?:filter-container|catalog-filters)[^\"']*[\"'][^>]*>.*?</div>\s*\n?",
        "", new_html, flags=re.S,
    )
    new_html = re.sub(
        r"[ \t]*<(label|button)\b[^>]*>(?:(?!</?(?:label|button)\b).)*?Бесплатно.*?</\1>\s*\n?",
        lambda m: m.group(0) if "card" in m.group(0) else "",
        new_html, flags=re.S,
    )
    new_html = re.sub(r"[ \t]*<style id=\"catalogFiltersStyle\">.*?</style>\s*\n?", "", new_html, flags=re.S)

    catalog_div = re.search(r"([ \t]*)<div\b[^>]*\bid\s*=\s*[\"']catalog[\"'][^>]*>\s*</div>", new_html)
    indent = catalog_div.group(1) or "    "
    markup = _FREE_FILTER_MARKUP.replace("    <", indent + "<").replace("\n      ", "\n" + indent + "  ")
    new_html = new_html[: catalog_div.start()] + markup + new_html[catalog_div.start():]

    if "</head>" in new_html:
        new_html = new_html.replace("</head>", "  " + _FREE_FILTER_STYLE + "\n</head>", 1)

    new_script = """<script>
    const container = document.getElementById("catalog");
    const filterButtons = Array.from(document.querySelectorAll("#catalogFilters [data-filter]"));

    function renderCatalog(freeOnly) {
      container.innerHTML = "";
      const list = freeOnly
        ? LESSONS.filter(function (lesson) { return Number(lesson.price) === 0; })
        : LESSONS;
      list.forEach(function (lesson) {
        const card = document.createElement("div");
        card.className = "card";
        card.dataset.price = String(lesson.price);
        card.innerHTML =
          "<h2>" + lesson.title + "</h2>" +
          "<div class='meta'>" + lesson.date + " · " + lesson.room + "</div>" +
          "<div class='price'>" + formatPrice(lesson.price) + "</div>" +
          "<a class='button' href='lesson.html?id=" + lesson.id + "'>" + "__LINK_LABEL__" + "</a>";
        container.appendChild(card);
      });
      filterButtons.forEach(function (btn) {
        const active = (btn.dataset.filter === "free") === Boolean(freeOnly);
        btn.classList.toggle("is-active", active);
        btn.setAttribute("aria-pressed", String(active));
      });
    }

    filterButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderCatalog(btn.dataset.filter === "free");
      });
    });
    renderCatalog(false);
  </script>""".replace("__LINK_LABEL__", link_label.replace('"', "&quot;"))

    script_m = re.search(r"<script>\s*const container\s*=\s*document\.getElementById\(\s*[\"']catalog[\"']\s*\).*?</script>", new_html, flags=re.S)
    new_html = new_html[: script_m.start()] + new_script + new_html[script_m.end():]

    if new_html == html:
        return None
    return {
        "model_name": "Правила T4 (фильтр «Бесплатно»)",
        "summary": (
            "Добавил над списком карточек каталога (index.html) панель фильтров с кнопками «Все» и «Бесплатно»: "
            "«Бесплатно» оставляет только 4 бесплатных занятия (price === 0), «Все» снова показывает все 6."
        ),
        "files": {"index.html": new_html},
    }

def _collapse_constructor_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """Копия задачи конструктора, где повторные правки одного элемента склеены в итоговые."""
    if not isinstance(task, dict):
        return task
    changed = {}
    for key in ("source_message", "change"):
        value = task.get(key)
        if isinstance(value, str) and constructor_edits.is_constructor_message(value):
            collapsed = constructor_edits.collapse_message(value)
            if collapsed != value:
                changed[key] = collapsed
    if not changed:
        return task
    merged = dict(task)
    merged.update(changed)
    return merged


def run_editor_agent(
    task: Dict[str, Any],
    workspace_files: Dict[str, str],
    mode: str = "demo",
    attempt_number: int = 1,
    rejection_comment: str = "",
    simulate_error: bool = False,
    api_override: Optional[Dict[str, str]] = None,
    background: bool = False,
) -> Dict[str, Any]:
    if not simulate_error and not rejection_comment:
        source = str(task.get("source_message") or "")
        if constructor_edits.is_constructor_message(source):
            declared = task.get("files") or None
            direct = constructor_edits.apply_constructor_changes(source, workspace_files, declared)
            if direct:
                return {
                    "model_name": "Правила (правки конструктора)",
                    "summary": "Применил итоговые правки из конструктора: " + ", ".join(direct) + ".",
                    "files": direct,
                }
    task = _collapse_constructor_task(task)
    if not simulate_error and not rejection_comment:
        declared = set(task.get("files") or [])
        direct_tag = html_tag_mentions.simple_tag_edit(task, workspace_files) if declared else None
        if direct_tag and set(direct_tag[0]) <= declared:
            return {
                "model_name": "Правила (правка названного HTML-тега)",
                "summary": direct_tag[1],
                "files": direct_tag[0],
            }
    if not simulate_error:
        case = _preset_case(task) if mode == "api" and not rejection_comment and not ollama_agent.answers(task) else ""
        if case in {"T1", "T6", "T8"}:
            card = clarify_task(task, mode="api", api_override=api_override)
            if task.get("change") == card["change"]:
                chosen = set(task.get("files") or [])
                changes = _preset_edits(case, {name: value for name, value in workspace_files.items() if name in chosen})
                if not changes:
                    raise ollama_agent.AgentError("В подтверждённых файлах исходный фрагмент уже изменён или отсутствует.")
                return {"model_name": "Правила (учебный сценарий)", "summary": card["title"], "files": changes}
        edit = _confirmed_element_edit(task) if not rejection_comment else None
        if edit and (task.get("change") or "").strip() == (task.get("source_message") or "").strip():
            try:
                changes = element_edits.apply(edit, workspace_files, _element_edit_color(edit))
            except ValueError as error:
                raise ollama_agent.AgentError(str(error)) from error
            if not changes:
                raise ollama_agent.AgentError("Эта правка уже есть на сайте.")
            if not changes.keys() <= set(task.get("files") or []):
                raise ollama_agent.AgentError("Заново уточните карточку, чтобы подтвердить все файлы для правки.")
            return {
                "model_name": "Правила (точечная правка элементов)",
                "summary": task.get("title") or "Изменил указанные элементы.",
                "files": changes,
            }
        link = stylesheet_links.requested_link(task) if not rejection_comment else None
        if link:
            stylesheet, page = link
            declared = set(task.get("files") or [])
            if page in declared and declared <= {stylesheet, page}:
                missing = [name for name in link if name not in workspace_files]
                if missing:
                    raise ollama_agent.AgentError(f"В текущей версии сайта отсутствует файл {', '.join(missing)}.")
                try:
                    updated = stylesheet_links.connect_stylesheet(workspace_files[page], page, stylesheet)
                except ValueError as error:
                    raise ollama_agent.AgentError(str(error)) from error
                return {
                    "model_name": "Правила (подключение CSS)",
                    "summary": f"Подключил {stylesheet} в <head> страницы {page}.",
                    "files": {page: updated},
                }
        # T4: фильтр «Бесплатно» в каталоге — детерминированно (и для api, и для demo)
        free_filter_res = _apply_free_catalog_filter(task, workspace_files)
        if free_filter_res:
            return free_filter_res

    if mode == "api":
        # 1. Быстрый путь по правилам для простых стилевых/текстовых правок выбранного элемента
        if not simulate_error:
            fast_res = _try_fast_selector_edit(task, workspace_files, rejection_comment=rejection_comment)
            if fast_res:
                return fast_res

        cfg = model_config(api_override)
        if ollama_agent.endpoint(cfg["LLM_BASE_URL"]):
            return ollama_agent.edit_site(cfg, task, workspace_files, rejection_comment, background=background)
        raise ollama_agent.AgentError(
            "ИИ работает только через локальную Ollama (http://127.0.0.1:11434, модель qwen3:4b)."
        )

    image_res = None if simulate_error else apply_demo_image_insert(task, workspace_files)
    if image_res:
        return image_res

    # ДЕМО-АГЕНТ (полностью рабочий локальный исполнитель по T1-T8 на демо-сайте и произвольным задачам на любых репозиториях)
    mid = task.get("source_message_id", "")
    is_primary_site = _is_study_open_city_slug(task.get("site_slug") or PRIMARY_SITE_SLUG)
    change_low = (task.get("change", "") + " " + task.get("source_message", "")).lower()
    target_files = task.get("files") or []
    proposed: Dict[str, str] = {}
    summary = ""

    # 0. Быстрая правка выбранного мышкой элемента (работает на ЛЮБОМ подключённом сайте)
    if not simulate_error:
        fast_demo = _try_fast_selector_edit(task, workspace_files, rejection_comment=rejection_comment)
        if fast_demo:
            return fast_demo

    # --- T1: Заменить "Далее" -> "Открыть карточку" (только для учебного сайта) ---
    if is_primary_site and "index.html" in workspace_files and (
        mid == "T1" or ("далее" in change_low and "открыть карточку" in change_low) or (
            "кнопк" in change_low and "index.html" in target_files and "фильтр" not in change_low and ">Далее</a>" in workspace_files["index.html"]
        )
    ):
        html = workspace_files["index.html"]
        # Определяем целевой текст (по умолчанию «Открыть карточку»)
        m = re.search(r"на\s+[«\"]([^»\"]+)[»\"]", task.get("change", ""))
        new_label = m.group(1) if m else "Открыть карточку"

        if simulate_error and attempt_number == 1 and not rejection_comment:
            # Реалистичная ошибка со слайда 5 презентации Notamedia: поменял текст И сломал ссылку!
            html_mod = html.replace(
                "href='lesson.html?id=\" + lesson.id + \"'>Далее</a>",
                f"href='signup.html?lesson=\" + lesson.id + \"'>{new_label}</a>",
            )
            proposed["index.html"] = html_mod
            summary = (
                f"Заменил текст кнопки на «{new_label}» в index.html "
                "(внимание: агент ошибочно изменил адрес ссылки на signup.html — посмотрите Diff!)."
            )
        else:
            html_mod = html.replace(">Далее</a>", f">{new_label}</a>")
            proposed["index.html"] = html_mod
            summary = (
                f"Исправил по комментарию: вернул прежнюю ссылку lesson.html?id=... и оставил текст «{new_label}»."
                if rejection_comment
                else f"Заменил текст кнопки «Далее» на «{new_label}» в index.html, ссылка lesson.html?id=... сохранена."
            )

    # --- T2: Сделать кнопку заметнее ---
    elif is_primary_site and "styles.css" in workspace_files and (mid == "T2" or ("заметнее" in change_low and "кнопк" in change_low)):
        css = workspace_files["styles.css"]
        if simulate_error and attempt_number == 1 and not rejection_comment:
            # Ошибка: перекрасил не ту кнопку и сломал контраст
            css_mod = css.replace("background: #2f6fde;", "background: #f59e0b;")
            proposed["styles.css"] = css_mod
            summary = "Изменил цвет базового класса .button (вместо .button-secondary)."
        else:
            css_mod = css.replace(
                ".button-secondary {\n  background: #e9edf2;\n  color: #9aa3ad;\n}",
                ".button-secondary {\n  background: #1d4ed8;\n  color: #ffffff;\n  font-weight: bold;\n  box-shadow: 0 2px 8px rgba(29, 78, 216, 0.35);\n}",
            )
            if css_mod == css:
                css_mod = css.replace(
                    "background: #e9edf2;\r\n  color: #9aa3ad;",
                    "background: #1d4ed8;\r\n  color: #ffffff;\r\n  font-weight: bold;",
                )
            proposed["styles.css"] = css_mod
            summary = "Сделал кнопку «Записаться» (.button-secondary) контрастной и заметной в styles.css."

    # --- T3: Упростить форму записи ---
    elif is_primary_site and "signup.html" in workspace_files and (mid == "T3" or ("форм" in change_low and "упрост" in change_low)):
        simplified_signup = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Запись на занятие — центр «Открытый город»</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <div class="notice">Вымышленный учебный сайт для хакатона. Недочёты оставлены намеренно. Персональные данные не вводить.</div>
  <header>
    <nav>
      <a href="index.html">Каталог</a>
      <a href="signup.html">Запись</a>
      <a href="about.html">О центре</a>
    </nav>
  </header>
  <main>
    <h1>Запись на занятие</h1>
    <p>Учебная форма: данные никуда не отправляются. Вместо имени и контактов используется учебный код.</p>
    <form id="signup" onsubmit="return false">
      <label for="code">Учебный код *</label>
      <input id="code" type="text" placeholder="Например, TEST-01">

      <label for="lessonSelect">Занятие *</label>
      <select id="lessonSelect"></select>

      <label for="comment">Комментарий (необязательно)</label>
      <textarea id="comment" rows="3" placeholder="Пожелания к занятию"></textarea>

      <label><input type="checkbox" id="rules"> Я прочитал правила центра *</label>

      <p><button class="button" type="button" id="send">Записаться</button></p>
      <p id="result"></p>
    </form>
  </main>
  <footer>© 2019 Центр «Открытый город». Учебный пример.</footer>

  <script src="catalog.js"></script>
  <script>
    const select = document.getElementById("lessonSelect");
    const preselected = Number(new URLSearchParams(location.search).get("lesson"));
    LESSONS.forEach(function (l) {
      const option = document.createElement("option");
      option.value = l.id;
      option.textContent = l.title;
      if (l.id === preselected) option.selected = true;
      select.appendChild(option);
    });
    document.getElementById("send").addEventListener("click", function () {
      const errors = [];
      if (document.getElementById("code").value.trim() === "") {
        errors.push("укажите учебный код");
      }
      if (!document.getElementById("rules").checked) {
        errors.push("подтвердите согласие с правилами центра");
      }
      const result = document.getElementById("result");
      if (errors.length > 0) {
        result.style.color = "#b91c1c";
        result.textContent = "Проверьте форму: " + errors.join(", ") + ".";
      } else {
        result.style.color = "#15803d";
        result.textContent = "Учебная запись оформлена. Данные никуда не отправлялись.";
      }
    });
  </script>
</body>
</html>
"""
        proposed["signup.html"] = simplified_signup
        summary = "Упростил форму записи в signup.html (оставил учебный код, занятие, необязательный комментарий и правила) и добавил понятные сообщения об ошибках."

    # --- T4: Фильтр «Бесплатно» ---
    elif is_primary_site and "index.html" in workspace_files and (mid == "T4" or ("фильтр" in change_low and "бесплатно" in change_low)):
        html = workspace_files["index.html"]
        new_main = """  <main>
    <h1>Каталог занятий</h1>
    <div style="margin-bottom: 16px;">
      <label style="display:inline-flex;align-items:center;gap:8px;cursor:pointer;font-weight:bold;">
        <input type="checkbox" id="freeOnly"> Бесплатно (только бесплатные занятия)
      </label>
    </div>
    <div class="catalog" id="catalog"></div>
  </main>"""
        new_script = """  <script>
    const container = document.getElementById("catalog");
    const freeCheckbox = document.getElementById("freeOnly");

    function renderCatalog() {
      container.innerHTML = "";
      const list = freeCheckbox.checked
        ? LESSONS.filter(function (l) { return l.price === 0; })
        : LESSONS;
      list.forEach(function (lesson) {
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML =
          "<h2>" + lesson.title + "</h2>" +
          "<div class='meta'>" + lesson.date + " · " + lesson.room + "</div>" +
          "<div class='price'>" + formatPrice(lesson.price) + "</div>" +
          "<a class='button' href='lesson.html?id=" + lesson.id + "'>Далее</a>";
        container.appendChild(card);
      });
    }

    freeCheckbox.addEventListener("change", renderCatalog);
    renderCatalog();
  </script>"""
        html_mod = re.sub(r"  <main>.*?</main>", new_main, html, flags=re.S)
        html_mod = re.sub(r"  <script>\s*const container.*?</script>", new_script, html_mod, flags=re.S)
        proposed["index.html"] = html_mod
        summary = "Добавил фильтр «Бесплатно» в index.html: при выборе отображаются только 4 бесплатных занятия, при снятии — все 6."

    # --- T6: Год 2019 -> 2026 на всех 4 страницах ---
    elif is_primary_site and (mid == "T6" or ("2019" in change_low and "2026" in change_low)):
        for page_name in ["index.html", "lesson.html", "signup.html", "about.html"]:
            if page_name in workspace_files:
                proposed[page_name] = workspace_files[page_name].replace("© 2019", "© 2026")
        summary = "Заменил год «© 2019» на «© 2026» в подвале всех 4 HTML-страниц."

    # --- T8: Опечатка програмирования -> программирования ---
    elif is_primary_site and "catalog.js" in workspace_files and (mid == "T8" or ("програмирования" in change_low or "опечатк" in change_low)):
        js = workspace_files["catalog.js"]
        if simulate_error and attempt_number == 1 and not rejection_comment:
            # Ошибка: исправил опечатку, но ещё и самовольно поменял цену платного занятия
            js_mod = js.replace("програмирования", "программирования").replace("price: 500", "price: 0")
            proposed["catalog.js"] = js_mod
            summary = "Исправил опечатку в catalog.js (симулирована лишняя правка цены занятия #3)."
        else:
            proposed["catalog.js"] = js.replace("програмирования", "программирования")
            summary = "Исправил опечатку «програмирования» → «программирования» в catalog.js, остальные данные не тронуты."

    # --- Адаптивность таблицы на about.html (375px) ---
    elif is_primary_site and "styles.css" in workspace_files and ".schedule-table { width: 1100px; }" in workspace_files["styles.css"] and (
        "about.html" in target_files or "таблиц" in change_low or "375" in change_low
    ):
        css = workspace_files["styles.css"]
        proposed["styles.css"] = css.replace(
            ".schedule-table { width: 1100px; }",
            ".schedule-table { width: 100%; border-collapse: collapse; }",
        )
        summary = "Сделал таблицу расписания .schedule-table адаптивной (width: 100%) в styles.css для корректного отображения на 375 px."

    # --- Универсальный фолбэк для любых пользовательских задач и подключённых репозиториев ---
    else:
        default_choice = next(
            (f for f in workspace_files if f.lower() in {"index.html", "index.htm"}),
            next(iter(workspace_files.keys()), "index.html"),
        )
        chosen = target_files[0] if target_files and target_files[0] in workspace_files else default_choice
        content = workspace_files[chosen]
        pair = re.search(
            r"[«\"]([^»\"]+)[»\"].*?(?:на|→|->)\s*[«\"]([^»\"]+)[»\"]",
            task.get("change", "") + "\n" + task.get("source_message", ""),
        )
        if pair:
            old_txt, new_txt = pair.group(1), pair.group(2)
            replaced_files = []
            search_pool = [f for f in target_files if f in workspace_files] or list(workspace_files.keys())
            for fname in search_pool:
                if old_txt in workspace_files[fname]:
                    proposed[fname] = workspace_files[fname].replace(old_txt, new_txt)
                    replaced_files.append(fname)
            if replaced_files:
                summary = f"Заменил «{old_txt}» на «{new_txt}» в файле(ах): {', '.join(replaced_files)}."
        if not proposed:
            note = task.get("expected_result") or task.get("title") or "Обновление по задаче"
            if chosen.lower().endswith((".html", ".htm")) and "</h1>" in content:
                proposed[chosen] = content.replace(
                    "</h1>",
                    f"</h1>\n    <p class='meta' data-agent-note='true'>{note}</p>",
                    1,
                )
            else:
                proposed[chosen] = f"/* {note} */\n" + content
            summary = f"Применил изменение в {chosen} согласно карточке задачи."

    return {
        "model_name": "Demo-Agent (локальный симулятор)",
        "summary": summary,
        "files": proposed,
    }


# =====================================================================
# 4. АГЕНТ-ПРОВЕРЯЮЩИЙ (Reviewer: правила + локальная Ollama / внешний API)
# =====================================================================

REVIEWER_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["ok", "warn", "error"]},
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["ok", "warn", "error"]},
                    "text": {"type": "string"},
                },
                "required": ["severity", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["verdict", "notes"],
    "additionalProperties": False,
}

REVIEWER_SYSTEM_PROMPT = (
    "Ты независимый агент-проверяющий (code reviewer) правок сайта. "
    "Сравни unified diff с карточкой задачи и критериями приёмки. "
    "Отметь лишние изменения (то, о чём не просили), поломку ссылок/логики или нарушения критериев. "
    "Если замечаний нет, верни verdict='ok' и одно краткое подтверждение по-русски. "
    "Пиши кратко по-русски, строго по JSON-схеме."
)


def _call_ollama_reviewer(
    cfg: Dict[str, Any],
    system_prompt: str,
    user_data: Dict[str, Any],
    *,
    predict: int = 220,
    timeout: int = 35,
) -> Dict[str, Any]:
    """Локальный вызов Ollama /api/chat для агента-проверяющего с единым num_ctx и JSON-схемой."""
    url = ollama_agent.endpoint(cfg.get("LLM_BASE_URL", ""))
    if not url:
        raise ollama_agent.AgentError("Для локального ревьюера нужен адрес Ollama на loopback.")
    model_name = ollama_agent.normalize_model(cfg.get("LLM_MODEL"))
    body = {
        "model": model_name,
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "format": REVIEWER_SCHEMA,
        "options": {
            "temperature": 0,
            "num_ctx": ollama_agent.default_num_ctx(),
            "num_predict": predict,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_data, ensure_ascii=False)},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), ollama_agent.LocalOnlyRedirect())
    with ollama_queue.ollama_slot():
        with opener.open(req, timeout=timeout) as resp:
            result = json.load(resp)
    parsed = json.loads(result["message"]["content"])
    if not isinstance(parsed, dict):
        raise ValueError("JSON root must be an object")
    return parsed


def _run_rule_reviewer(
    task: Dict[str, Any],
    diff_text: str,
    changed_files: List[str],
    out_of_scope_files: List[str],
) -> List[Dict[str, Any]]:
    """Детерминированные жёсткие правила проверки diff (всегда выполняются первыми)."""
    notes: List[Dict[str, Any]] = []
    if not diff_text.strip():
        notes.append({
            "severity": "warn",
            "text": "Файлы не изменились относительно текущей рабочей версии.",
            "mode": "rules",
        })
        return notes

    if out_of_scope_files:
        notes.append(
            {
                "severity": "error",
                "text": f"Внимание: изменены файлы вне списка задачи ({', '.join(out_of_scope_files)}).",
                "mode": "rules",
            }
        )

    # Ловим случайную подмену ссылки в index.html
    if "-        \"<a class='button' href='lesson.html?id=" in diff_text and "+        \"<a class='button' href='signup.html" in diff_text:
        notes.append(
            {
                "severity": "error",
                "text": "ОБНАРУЖЕНА ЛИШНЯЯ ПРАВКА: вместе с текстом кнопки изменена ссылка href (с lesson.html на signup.html)! Рекомендуется отклонить с комментарием.",
                "mode": "rules",
            }
        )

    # Ловим случайное изменение цены при правке опечатки
    if "-    price: 500," in diff_text and "+    price: 0," in diff_text and "цен" not in task.get("change", "").lower():
        notes.append(
            {
                "severity": "error",
                "text": "ОБНАРУЖЕНА ЛИШНЯЯ ПРАВКА: изменена цена платного занятия (500 → 0), хотя в задаче просили исправить только опечатку!",
                "mode": "rules",
            }
        )

    # Ловим подмену .button вместо .button-secondary
    if "-  background: #2f6fde;" in diff_text and "заметнее" in task.get("source_message", "").lower():
        notes.append(
            {
                "severity": "warn",
                "text": "Подозрительная правка: изменён основной класс .button на всех страницах вместо точечной кнопки .button-secondary.",
                "mode": "rules",
            }
        )

    return notes


def _normalize_llm_reviewer_notes(raw_notes: Any, mode_label: str) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    if not isinstance(raw_notes, list):
        return cleaned
    for item in raw_notes[:6]:
        if isinstance(item, str):
            text = item.strip()
            if text:
                cleaned.append({"severity": "warn", "text": text[:500], "mode": mode_label})
            continue
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity") or "warn").strip().lower()
        if sev not in ("ok", "warn", "error"):
            sev = "warn"
        text = str(item.get("text") or item.get("message") or "").strip()
        if text:
            cleaned.append({"severity": sev, "text": text[:500], "mode": mode_label})
    return cleaned


def _merge_reviewer_notes(
    rule_notes: List[Dict[str, Any]],
    llm_notes: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not rule_notes:
        return llm_notes
    merged = list(rule_notes)
    seen = {str(n.get("text") or "").strip().lower() for n in merged}
    for note in llm_notes:
        # Если жёсткие правила уже нашли ошибку/предупреждение, не добавляем противоречащий ok от модели
        if note.get("severity") == "ok":
            continue
        key = str(note.get("text") or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            merged.append(note)
    return merged


def run_reviewer_agent(
    task: Dict[str, Any],
    diff_text: str,
    changed_files: List[str],
    out_of_scope_files: List[str],
    mode: str = "demo",
    api_override: Optional[Dict[str, str]] = None,
    skip_llm: bool = False,
) -> List[Dict[str, Any]]:
    # 1. Всегда сначала выполняем детерминированные жёсткие правила
    rule_notes = _run_rule_reviewer(task, diff_text, changed_files, out_of_scope_files)
    if not diff_text.strip():
        return rule_notes

    fallback_used = False
    if mode == "api" and not skip_llm:
        cfg = model_config(api_override)
        base_url = cfg.get("LLM_BASE_URL", "")
        if ollama_agent.endpoint(base_url):
            user_data = {
                "task_change": str(task.get("change") or task.get("source_message") or "")[:600],
                "expected_result": str(task.get("expected_result") or "")[:400],
                "acceptance_checks": list(task.get("acceptance_checks") or [])[:5],
                "declared_files": list(task.get("files") or []),
                "changed_files": list(changed_files or []),
                "out_of_scope_files": list(out_of_scope_files or []),
                "diff": diff_text[:3500],
            }
            try:
                res = _call_ollama_reviewer(
                    cfg,
                    REVIEWER_SYSTEM_PROMPT,
                    user_data,
                    predict=220,
                    timeout=35,
                )
                llm_notes = _normalize_llm_reviewer_notes(res.get("notes"), "ollama")
                if not llm_notes:
                    verdict = str(res.get("verdict") or "ok").strip().lower()
                    if verdict not in ("ok", "warn", "error"):
                        verdict = "ok"
                    llm_notes = [{
                        "severity": verdict,
                        "text": (
                            f"Проверка локальной моделью пройдена: изменения в файлах {', '.join(changed_files)} соответствуют задаче."
                            if verdict == "ok"
                            else "Локальная модель отметила потенциальные замечания в diff."
                        ),
                        "mode": "ollama",
                    }]
                return _merge_reviewer_notes(rule_notes, llm_notes)
            except Exception:
                fallback_used = True
        elif cfg.get("LLM_API_KEY"):
            system = (
                "Ты независимый агент-проверяющий (code reviewer). Сравни diff с карточкой задачи. "
                "Отметь лишние изменения (то, о чём не просили) или нарушения критериев приёмки. "
                'Верни JSON: {"notes": [{"severity": "ok|warn|error", "text": "..."}]}'
            )
            usr = (
                f"Задача: {task.get('change')}\n"
                f"Ожидаемый результат: {task.get('expected_result')}\n"
                f"DIFF:\n{diff_text[:5000]}"
            )
            try:
                res = _call_openai_compat(system, usr, cfg["LLM_API_KEY"], base_url, cfg["LLM_MODEL"])
                llm_notes = _normalize_llm_reviewer_notes(res.get("notes"), "api")
                if llm_notes:
                    return _merge_reviewer_notes(rule_notes, llm_notes)
            except Exception:
                fallback_used = True

    if rule_notes:
        if fallback_used:
            return [{**n, "fallback": True} for n in rule_notes]
        return rule_notes

    ok_note: Dict[str, Any] = {
        "severity": "ok",
        "text": f"Лишних изменений не обнаружено. Изменения есть только в файлах: {', '.join(changed_files)} и соответствует описанию задачи.",
        "mode": "rules",
    }
    if fallback_used:
        ok_note["fallback"] = True
    return [ok_note]
