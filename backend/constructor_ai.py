"""
Модуль ИИ-помощника для конструктора сайтов Notamedia.
Поддерживает:
1) Генерацию страницы из короткого описания (список блоков JSON).
2) Проактивные подсказки «Что можно улучшить» и советы по выбранному блоку.
3) Ответы на вопросы «Спросить ИИ» с возможностью применить правку в один клик.

Когда LLM недоступен (например, нет ключа или Ollama выключен),
автоматически срабатывают понятные правила и шаблоны без падений.
"""

import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from backend import ollama_agent
from backend.llm_service import _call_openai_compat, _extract_json_block, load_env_config, model_config

# Разрешённые типы блоков для генерации и добавления
ALLOWED_BLOCK_TYPES = {
    "hero",
    "heading",
    "text",
    "button",
    "cards",
    "form",
    "footer",
    "image",
}

# Разрешённые действия для подсказок
ALLOWED_HINT_ACTIONS = {
    "set_text",
    "set_style",
    "set_attr",
    "add_block",
}

HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
TAG_RE = re.compile(r"<[^>]+>")

# Небольшой словарь частых опечаток для проверки без LLM
TYPO_DICT: Dict[str, str] = {
    "приветсвуем": "приветствуем",
    "програмирование": "программирование",
    "програмирования": "программирования",
    "програмированию": "программированию",
    "записатся": "записаться",
    "учится": "учиться",
    "бесплатнй": "бесплатный",
    "бесплатноя": "бесплатная",
    "контакы": "контакты",
    "учасник": "участник",
    "учасников": "участников",
    "телефн": "телефон",
    "преподователь": "преподаватель",
    "преподователи": "преподаватели",
    "подробне": "подробнее",
    "остате": "оставьте",
    "занятя": "занятия",
    "школьниов": "школьников",
    "стоиомсть": "стоимость",
    "расписане": "расписание",
}


def _clean_text(value: Any, max_len: int = 300) -> str:
    """Убираем HTML-теги, лишние пробелы и длинное тире из текста."""
    if value is None:
        return ""
    text = TAG_RE.sub("", str(value))
    text = text.replace("—", ": ").replace("–", "-")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _clean_color(value: Any, default: str) -> str:
    """Оставляем только безопасный hex-цвет."""
    s = str(value or "").strip()
    if HEX_COLOR_RE.match(s):
        return s.lower()
    return default


def _parse_rgb(color_str: str) -> Optional[Tuple[int, int, int]]:
    """Разбираем #hex или rgb(r, g, b) в кортеж (r, g, b)."""
    if not color_str:
        return None
    s = color_str.strip().lower()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6 and all(c in "0123456789abcdef" for c in h):
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return None
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", s)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    return None


def _rel_luminance(rgb: Tuple[int, int, int]) -> float:
    def channel(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else math.pow((x + 0.055) / 1.055, 2.4)

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast_ratio(fg: str, bg: str) -> Optional[float]:
    """Считаем контраст по формуле WCAG (от 1.0 до 21.0)."""
    c1 = _parse_rgb(fg)
    c2 = _parse_rgb(bg)
    if not c1 or not c2:
        return None
    l1 = _rel_luminance(c1)
    l2 = _rel_luminance(c2)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _can_try_llm(cfg: Dict[str, str]) -> bool:
    """Проверяем, задан ли локальный адрес Ollama."""
    base = cfg.get("LLM_BASE_URL", "").strip().lower()
    if "localhost" in base or "127.0.0.1" in base:
        return True
    return False


CONSTRUCTOR_HINTS_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["suggestions"],
    "properties": {
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "reason", "selector", "action", "value"],
                "properties": {
                    "title": {"type": "string"},
                    "reason": {"type": "string"},
                    "selector": {"type": "string"},
                    "action": {"type": "string", "enum": ["set_text", "set_style", "add_block"]},
                    "value": {
                        "anyOf": [
                            {"type": "string"},
                            {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "color": {"type": "string"},
                                    "backgroundColor": {"type": "string"},
                                    "fontSize": {"type": "string"},
                                    "type": {"type": "string"},
                                    "text": {"type": "string"},
                                    "bg_color": {"type": "string"},
                                    "title": {"type": "string"},
                                    "subtitle": {"type": "string"},
                                    "button_text": {"type": "string"},
                                },
                            },
                        ]
                    },
                },
            },
        }
    },
}

CONSTRUCTOR_ASK_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["answer"],
    "properties": {
        "answer": {"type": "string"},
        "proposed_change": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "selector", "action", "value"],
                    "properties": {
                        "label": {"type": "string"},
                        "selector": {"type": "string"},
                        "action": {"type": "string", "enum": ["set_text", "set_style", "add_block"]},
                        "value": {
                            "anyOf": [
                                {"type": "string"},
                                {
                                    "type": "object",
                                    "additionalProperties": False,
                                    "properties": {
                                        "color": {"type": "string"},
                                        "backgroundColor": {"type": "string"},
                                        "fontSize": {"type": "string"},
                                        "type": {"type": "string"},
                                        "text": {"type": "string"},
                                        "bg_color": {"type": "string"},
                                        "title": {"type": "string"},
                                    },
                                },
                            ]
                        },
                    },
                },
            ]
        },
    },
}


def _is_valid_json_reply(parsed: Any, required_keys: Optional[Tuple[str, ...]]) -> bool:
    if not isinstance(parsed, dict):
        return False
    if required_keys and not any(k in parsed for k in required_keys):
        return False
    return True


def _try_llm_json(
    system_prompt: str,
    user_prompt: str,
    api_override: Optional[dict] = None,
    num_predict: int = 500,
    temperature: float = 0.15,
    timeout: int = 25,
    response_format: Any = "json",
    required_keys: Optional[Tuple[str, ...]] = None,
) -> Optional[dict]:
    """Пробуем запросить JSON у настроенной LLM; при любой ошибке возвращаем None."""
    cfg = model_config(api_override)
    if not _can_try_llm(cfg):
        return None
    api_key = cfg.get("LLM_API_KEY", "").strip() or "ollama"
    base_url = cfg.get("LLM_BASE_URL", "").strip()
    model = ollama_agent.normalize_model(cfg.get("LLM_MODEL"))
    # Для локального Ollama используем /api/chat с think=False и строгой JSON-схемой
    ollama_url = ollama_agent.endpoint(base_url)
    if ollama_url and ("localhost:11434" in ollama_url or "127.0.0.1:11434" in ollama_url):
        attempts = [
            (system_prompt, user_prompt, temperature),
            (
                system_prompt + "\nНе повторяй входные данные. Верни только JSON строго по схеме.",
                user_prompt,
                0.05,
            ),
        ]
        for sys_p, usr_p, temp in attempts:
            payload = {
                "model": model,
                "stream": False,
                "think": False,
                "format": response_format,
                "options": {"temperature": temp, "num_predict": num_predict},
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": usr_p},
                ],
            }
            try:
                req = urllib.request.Request(
                    ollama_url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
                content = (raw.get("message") or {}).get("content") or ""
                res = _extract_json_block(content)
                if _is_valid_json_reply(res, required_keys):
                    return res
            except Exception:
                return None
        return None

    try:
        res = _call_openai_compat(system_prompt, user_prompt, api_key, base_url, model, raw_text=False)
        if _is_valid_json_reply(res, required_keys):
            return res
    except Exception:
        return None
    return None


def _sanitize_block(raw: Any) -> Optional[Dict[str, Any]]:
    """Строго валидируем один блок от LLM или шаблона."""
    if not isinstance(raw, dict):
        return None
    btype = str(raw.get("type", "")).strip().lower()
    if btype not in ALLOWED_BLOCK_TYPES:
        return None

    color = _clean_color(raw.get("color"), "#0f172a")
    bg_color = _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#ffffff")

    if btype == "hero":
        return {
            "type": "hero",
            "title": _clean_text(raw.get("title") or "Добро пожаловать", 120),
            "subtitle": _clean_text(raw.get("subtitle") or "Короткое описание предложения", 240),
            "button_text": _clean_text(raw.get("button_text") or "Записаться", 40),
            "color": color,
            "bg_color": _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#f1f5fb"),
        }
    if btype == "heading":
        return {
            "type": "heading",
            "text": _clean_text(raw.get("text") or "Заголовок раздела", 120),
            "color": color,
            "bg_color": bg_color,
        }
    if btype == "text":
        return {
            "type": "text",
            "text": _clean_text(raw.get("text") or "Текст абзаца о вашем проекте.", 400),
            "color": _clean_color(raw.get("color"), "#334155"),
            "bg_color": bg_color,
        }
    if btype == "button":
        return {
            "type": "button",
            "text": _clean_text(raw.get("text") or "Оставить заявку", 48),
            "color": _clean_color(raw.get("color"), "#ffffff"),
            "bg_color": _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#0b67f5"),
        }
    if btype == "image":
        return {
            "type": "image",
            "caption": _clean_text(raw.get("caption") or "Фотография или схема", 100),
            "alt": _clean_text(raw.get("alt") or "", 120),
            "color": color,
            "bg_color": _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#e2e8f0"),
        }
    if btype == "cards":
        raw_items = raw.get("items")
        items: List[Dict[str, str]] = []
        if isinstance(raw_items, list):
            for it in raw_items[:6]:
                if isinstance(it, dict):
                    items.append(
                        {
                            "title": _clean_text(it.get("title") or "Пункт", 70),
                            "text": _clean_text(it.get("text") or "Короткое описание.", 180),
                            "meta": _clean_text(it.get("meta") or "", 50),
                        }
                    )
        if not items:
            items = [
                {"title": "Базовый", "text": "Основные занятия в группе.", "meta": "2 500 руб/мес"},
                {"title": "Продвинутый", "text": "Проекты и разбор с наставником.", "meta": "4 000 руб/мес"},
            ]
        return {
            "type": "cards",
            "title": _clean_text(raw.get("title") or "Программы и цены", 90),
            "items": items,
            "color": color,
            "bg_color": bg_color,
        }
    if btype == "form":
        raw_fields = raw.get("fields")
        fields: List[str] = []
        if isinstance(raw_fields, list):
            for f in raw_fields[:5]:
                cf = _clean_text(f, 40)
                if cf:
                    fields.append(cf)
        if not fields:
            fields = ["Ваше имя", "Телефон или Telegram"]
        return {
            "type": "form",
            "title": _clean_text(raw.get("title") or "Запись на занятие", 80),
            "fields": fields,
            "button_text": _clean_text(raw.get("button_text") or "Отправить заявку", 40),
            "color": color,
            "bg_color": _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#f8fafc"),
        }
    if btype == "footer":
        return {
            "type": "footer",
            "text": _clean_text(raw.get("text") or "Контакты: +7 (900) 000-00-00, hello@example.ru · 2026", 200),
            "color": _clean_color(raw.get("color"), "#475569"),
            "bg_color": _clean_color(raw.get("bg_color") or raw.get("bgColor"), "#f1f5f9"),
        }
    return None


def _fallback_generate_blocks(description: str) -> Dict[str, Any]:
    """Подбираем понятный шаблон блоков по ключевым словам описания."""
    desc = _clean_text(description, 400)
    low = desc.lower()

    wants_prices = any(k in low for k in ("цен", "тариф", "стоим", "прайс"))
    wants_form = any(k in low for k in ("запис", "заявк", "форм", "регистр"))
    wants_contacts = any(k in low for k in ("контакт", "телефон", "адрес", "почт"))

    if any(k in low for k in ("курс", "программир", "школ", "обуч", "python", "ит", "it", "код")):
        page_title = "Курс программирования для школьников"
        blocks: List[Dict[str, Any]] = [
            {
                "type": "hero",
                "title": "Курс программирования для школьников",
                "subtitle": "Учим писать сайты, игры и ботов на Python и JavaScript с нуля. Небольшие группы и практика с первого занятия.",
                "button_text": "Записаться на пробный урок",
                "color": "#0f172a",
                "bg_color": "#f1f5fb",
            },
            {
                "type": "image",
                "caption": "Фото: занятие в компьютерном классе",
                "alt": "Школьники на занятии по программированию",
                "color": "#334155",
                "bg_color": "#e2e8f0",
            },
            {
                "type": "cards",
                "title": "Программы и цены" if wants_prices else "Направления обучения",
                "items": [
                    {
                        "title": "Старт в Python (5-7 класс)",
                        "text": "Основы логики, простые игры и первые скрипты. 2 раза в неделю.",
                        "meta": "3 200 руб/мес",
                    },
                    {
                        "title": "Веб-разработка (8-11 класс)",
                        "text": "HTML, CSS, JavaScript и свой итоговый проект в портфолио.",
                        "meta": "3 900 руб/мес",
                    },
                ],
                "color": "#0f172a",
                "bg_color": "#ffffff",
            },
        ]
        if wants_form or True:
            blocks.append(
                {
                    "type": "form",
                    "title": "Запись на бесплатный пробный урок",
                    "fields": ["Имя ученика или родителя", "Телефон или Telegram", "Класс"],
                    "button_text": "Записаться",
                    "color": "#0f172a",
                    "bg_color": "#f8fafc",
                }
            )
        blocks.append(
            {
                "type": "footer",
                "text": "Контакты: Томск, ул. Учебная 12 · +7 (3822) 55-12-34 · school-code@example.ru · 2026"
                if wants_contacts
                else "Школа кода для школьников · 2026",
                "color": "#475569",
                "bg_color": "#f1f5f9",
            }
        )
        return {"page_title": page_title, "blocks": blocks}

    if any(k in low for k in ("кафе", "кофе", "пекарн", "еда", "ресторан", "пицц")):
        page_title = "Кофейня и пекарня"
        blocks = [
            {
                "type": "hero",
                "title": "Свежий кофе и выпечка каждый день",
                "subtitle": "Готовим с 8:00 утра: классический кофе, круассаны и тёплые завтраки рядом с домом.",
                "button_text": "Посмотреть меню",
                "color": "#0f172a",
                "bg_color": "#fef3c7",
            },
            {
                "type": "cards",
                "title": "Популярные позиции",
                "items": [
                    {"title": "Капучино 300 мл", "text": "На зерне свежей обжарки.", "meta": "190 руб"},
                    {"title": "Круассан с миндалём", "text": "Выпекаем каждое утро.", "meta": "160 руб"},
                ],
                "color": "#0f172a",
                "bg_color": "#ffffff",
            },
            {
                "type": "form",
                "title": "Предзаказ или бронь столика",
                "fields": ["Ваше имя", "Телефон", "Во сколько зайдёте"],
                "button_text": "Отправить",
                "color": "#0f172a",
                "bg_color": "#f8fafc",
            },
            {
                "type": "footer",
                "text": "Ежедневно 08:00-21:00 · пр. Ленина 45 · +7 (900) 111-22-33 · 2026",
                "color": "#475569",
                "bg_color": "#f1f5f9",
            },
        ]
        return {"page_title": page_title, "blocks": blocks}

    if any(k in low for k in ("магазин", "товар", "каталог", "доставк", "одежд")):
        page_title = "Каталог товаров"
        blocks = [
            {
                "type": "hero",
                "title": "Каталог товаров с доставкой",
                "subtitle": desc or "Понятные цены, быстрая доставка и помощь в выборе.",
                "button_text": "Выбрать товар",
                "color": "#0f172a",
                "bg_color": "#f1f5fb",
            },
            {
                "type": "cards",
                "title": "Хиты продаж",
                "items": [
                    {"title": "Базовый набор", "text": "Всё нужное для быстрого старта.", "meta": "1 490 руб"},
                    {"title": "Расширенный набор", "text": "Дополнительные аксессуары и гарантия.", "meta": "2 890 руб"},
                ],
                "color": "#0f172a",
                "bg_color": "#ffffff",
            },
            {
                "type": "form",
                "title": "Оформить заказ",
                "fields": ["Имя", "Телефон", "Адрес доставки"],
                "button_text": "Заказать",
                "color": "#0f172a",
                "bg_color": "#f8fafc",
            },
            {
                "type": "footer",
                "text": "Доставка по городу за 1 день · +7 (900) 222-33-44 · shop@example.ru · 2026",
                "color": "#475569",
                "bg_color": "#f1f5f9",
            },
        ]
        return {"page_title": page_title, "blocks": blocks}

    # Универсальный шаблон под любое описание
    short_title = desc[:64] if desc else "Новый сайт"
    blocks = [
        {
            "type": "hero",
            "title": short_title,
            "subtitle": "Краткое описание проекта и главная польза для посетителя.",
            "button_text": "Оставить заявку",
            "color": "#0f172a",
            "bg_color": "#f1f5fb",
        },
        {
            "type": "heading",
            "text": "Почему выбирают нас",
            "color": "#0f172a",
            "bg_color": "#ffffff",
        },
        {
            "type": "text",
            "text": "Работаем аккуратно, держим сроки и всегда на связи с заказчиком.",
            "color": "#334155",
            "bg_color": "#ffffff",
        },
        {
            "type": "cards",
            "title": "Тарифы и услуги" if wants_prices else "Что входит",
            "items": [
                {"title": "Основной пакет", "text": "Базовый набор услуг под вашу задачу.", "meta": "от 2 000 руб"},
                {"title": "Под ключ", "text": "Полное сопровождение от идеи до запуска.", "meta": "от 5 000 руб"},
            ],
            "color": "#0f172a",
            "bg_color": "#ffffff",
        },
    ]
    if wants_form or True:
        blocks.append(
            {
                "type": "form",
                "title": "Обратная связь",
                "fields": ["Ваше имя", "Телефон или почта"],
                "button_text": "Отправить",
                "color": "#0f172a",
                "bg_color": "#f8fafc",
            }
        )
    blocks.append(
        {
            "type": "footer",
            "text": "Контакты: +7 (900) 000-00-00 · info@example.ru · 2026"
            if wants_contacts
            else "Учебный проект · 2026",
            "color": "#475569",
            "bg_color": "#f1f5f9",
        }
    )
    return {"page_title": short_title, "blocks": blocks}


def generate_page_blocks(description: str, api_override: Optional[dict] = None) -> Dict[str, Any]:
    """
    Генерирует список блоков страницы из короткого описания.
    Сначала пробует LLM, при недоступности возвращает шаблон по правилам.
    """
    clean_desc = _clean_text(description, 500)
    if not clean_desc:
        return {"ok": False, "error": "Опишите, какой сайт нужно собрать."}

    sys_prompt = (
        "Ты помощник конструктора сайтов. Верни ТОЛЬКО валидный JSON-объект вида: "
        '{"page_title": "...", "blocks": [ ... ]}. '
        "Разрешённые type у блоков: hero, heading, text, button, cards, form, footer, image. "
        "Никакого HTML и скриптов в строках. Цвета только hex (#rrggbb). "
        "Пиши по-русски просто, без длинного тире."
    )
    usr_prompt = f"Собери структуру страницы (5-7 блоков) по описанию: {clean_desc}"

    llm_res = _try_llm_json(
        sys_prompt,
        usr_prompt,
        api_override=api_override,
        num_predict=850,
        temperature=0.15,
        timeout=45,
    )
    if llm_res and isinstance(llm_res.get("blocks"), list):
        valid_blocks: List[Dict[str, Any]] = []
        for raw_b in llm_res["blocks"][:10]:
            sb = _sanitize_block(raw_b)
            if sb:
                valid_blocks.append(sb)
        if len(valid_blocks) >= 2:
            return {
                "ok": True,
                "used_fallback": False,
                "note": "Собрано с помощью ИИ",
                "page_title": _clean_text(llm_res.get("page_title") or clean_desc[:60], 80),
                "blocks": valid_blocks,
            }

    fb = _fallback_generate_blocks(clean_desc)
    return {
        "ok": True,
        "used_fallback": True,
        "note": "ИИ недоступен, собрано по шаблону",
        "page_title": fb["page_title"],
        "blocks": fb["blocks"],
    }


def _find_typo(text: str) -> Optional[Tuple[str, str]]:
    """Ищем первую опечатку из словаря в тексте."""
    if not text:
        return None
    words = re.findall(r"[А-Яа-яЁёA-Za-z]+", text)
    for w in words:
        lw = w.lower()
        if lw in TYPO_DICT:
            repl = TYPO_DICT[lw]
            if w[0].isupper():
                repl = repl[0].upper() + repl[1:]
            return w, repl
    return None


def _rule_based_page_hints(blocks_summary: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Быстрые проактивные проверки страницы без LLM:
    - контраст кнопок и блоков (WCAG)
    - длина заголовков
    - опечатки из словаря
    - пустой alt у картинок
    - устаревший год в подвале
    - отсутствие контактов или формы записи
    """
    tips: List[Dict[str, Any]] = []
    has_contacts = False
    has_form = False
    has_cta = False
    has_footer = False

    for idx, b in enumerate(blocks_summary[:40]):
        sel = str(b.get("selector") or "").strip()
        tag = str(b.get("tag") or "").lower()
        text = str(b.get("text") or "").strip()
        color = str(b.get("color") or "")
        bg = str(b.get("bgColor") or "")
        alt = b.get("alt")
        low_text = text.lower()

        if tag == "footer" or "footer" in sel:
            has_footer = True
            if any(k in low_text for k in ("+7", "@", "тел", "контакт", "ул.", "пр.")):
                has_contacts = True
        if tag == "form" or "form" in sel:
            has_form = True
        if tag in ("button", "a") and (
            "button" in str(b.get("className") or "").lower()
            or "btn" in str(b.get("className") or "").lower()
            or tag == "button"
        ):
            has_cta = True

        # 1. Проверка контраста на кнопках и видимых блоках
        if sel and color and bg:
            ratio = _contrast_ratio(color, bg)
            if ratio is not None and ratio < 4.5:
                is_btn = tag in ("button", "a") or "btn" in str(b.get("className") or "").lower()
                tips.append(
                    {
                        "id": f"contrast-{idx}",
                        "title": "Кнопка сливается с фоном, сделать контрастнее?"
                        if is_btn
                        else "Низкий контраст текста, усилить читаемость?",
                        "reason": f"Контраст {ratio:.1f}:1 ниже нормы 4.5:1. Сделаем текст белым на синем фоне."
                        if is_btn
                        else f"Контраст {ratio:.1f}:1 ниже нормы 4.5:1. Сделаем текст темнее.",
                        "selector": sel,
                        "action": "set_style",
                        "value": {"color": "#ffffff", "backgroundColor": "#0b67f5"}
                        if is_btn
                        else {"color": "#0f172a", "backgroundColor": "#ffffff"},
                    }
                )

        # 2. Проверка опечаток из словаря
        typo = _find_typo(text)
        if typo and sel:
            bad, good = typo
            fixed_text = re.sub(rf"\b{re.escape(bad)}\b", good, text, count=1)
            tips.append(
                {
                    "id": f"typo-{idx}",
                    "title": f"Опечатка в слове «{bad}», исправить на «{good}»?",
                    "reason": "Найдена частая опечатка в тексте блока.",
                    "selector": sel,
                    "action": "set_text",
                    "value": fixed_text,
                }
            )

        # 3. Проверка длинного заголовка
        if tag in ("h1", "h2") and len(text) > 55 and sel:
            short = text[:48].rsplit(" ", 1)[0].rstrip(".,:;")
            tips.append(
                {
                    "id": f"long-head-{idx}",
                    "title": "Заголовок длинный, сократить?",
                    "reason": f"Сейчас {len(text)} симв. Короткий заголовок проще читать с телефона.",
                    "selector": sel,
                    "action": "set_text",
                    "value": short,
                }
            )

        # 4. Пустой alt у картинки
        if tag == "img" and (alt is None or str(alt).strip() == "") and sel:
            tips.append(
                {
                    "id": f"empty-alt-{idx}",
                    "title": "У картинки пустой alt, добавить описание?",
                    "reason": "Атрибут alt помогает доступности и отображается, если фото не загрузится.",
                    "selector": sel,
                    "action": "set_attr",
                    "value": {"attr": "alt", "val": "Иллюстрация раздела"},
                }
            )

        # 5. Устаревший год в подвале
        if (tag == "footer" or "footer" in sel) and re.search(r"\b20(1[5-9]|2[0-3])\b", text) and sel:
            new_footer = re.sub(r"\b20(1[5-9]|2[0-3])\b", "2026", text)
            tips.append(
                {
                    "id": f"old-year-{idx}",
                    "title": "В подвале указан старый год, обновить на 2026?",
                    "reason": "Актуальный год показывает, что сайт живой.",
                    "selector": sel,
                    "action": "set_text",
                    "value": new_footer,
                }
            )

    # 6. Отсутствие контактов в подвале
    if not has_contacts:
        tips.append(
            {
                "id": "missing-contacts",
                "title": "Нет контактов в подвале, добавить блок?",
                "reason": "Посетителю проще связаться, когда телефон и почта видны внизу страницы.",
                "selector": "body",
                "action": "add_block",
                "value": {
                    "type": "footer",
                    "text": "Контакты: +7 (3822) 55-12-34 · info@example.ru · г. Томск · 2026",
                    "color": "#475569",
                    "bg_color": "#f1f5f9",
                },
            }
        )

    # 7. Отсутствие формы записи
    if not has_form:
        tips.append(
            {
                "id": "missing-form",
                "title": "Нет формы записи, добавить блок?",
                "reason": "Форма на странице сразу собирает заявки без перехода по ссылкам.",
                "selector": "body",
                "action": "add_block",
                "value": {
                    "type": "form",
                    "title": "Быстрая запись",
                    "fields": ["Ваше имя", "Телефон или Telegram"],
                    "button_text": "Отправить заявку",
                    "color": "#0f172a",
                    "bg_color": "#f8fafc",
                },
            }
        )

    # 8. Отсутствие кнопки действия
    if not has_cta:
        tips.append(
            {
                "id": "missing-cta",
                "title": "Нет заметной кнопки действия, добавить?",
                "reason": "Главная кнопка подсказывает посетителю следующий шаг.",
                "selector": "body",
                "action": "add_block",
                "value": {
                    "type": "button",
                    "text": "Записаться сейчас",
                    "color": "#ffffff",
                    "bg_color": "#0b67f5",
                },
            }
        )

    return tips[:5]


def _rule_based_block_hints(kind: str, block: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Подсказки для одного выбранного блока без LLM."""
    sel = str(block.get("selector") or "").strip()
    tag = str(block.get("tag") or "").lower()
    text = str(block.get("text") or "").strip()
    if not sel:
        return []

    if kind == "make_noticeable":
        is_btn = tag in ("button", "a")
        return [
            {
                "id": "block-noticeable-1",
                "title": "Сделать блок заметнее (синий акцент)",
                "reason": "Добавим контрастный синий фон, белый текст и крупнее шрифт.",
                "selector": sel,
                "action": "set_style",
                "value": {
                    "backgroundColor": "#0b67f5",
                    "color": "#ffffff",
                    "fontSize": "17px" if is_btn else "20px",
                },
            },
            {
                "id": "block-noticeable-2",
                "title": "Выделить мягким зелёным акцентом",
                "reason": "Спокойный зелёный акцент хорошо подходит для кнопок записи и важных блоков.",
                "selector": sel,
                "action": "set_style",
                "value": {
                    "backgroundColor": "#009866",
                    "color": "#ffffff",
                    "fontSize": "16px" if is_btn else "18px",
                },
            },
        ]

    if kind == "fix_errors":
        fixed = text
        reasons: List[str] = []
        typo = _find_typo(fixed)
        if typo:
            fixed = re.sub(rf"\b{re.escape(typo[0])}\b", typo[1], fixed, count=1)
            reasons.append(f"исправлена опечатка «{typo[0]}» -> «{typo[1]}»")
        if "  " in fixed:
            fixed = re.sub(r"\s{2,}", " ", fixed)
            reasons.append("убраны двойные пробелы")
        if "—" in fixed:
            fixed = fixed.replace("—", ": ")
            reasons.append("убрано длинное тире")
        if fixed and fixed[0].islower() and fixed[0].isalpha():
            fixed = fixed[0].upper() + fixed[1:]
            reasons.append("заглавная буква в начале")

        if fixed != text:
            return [
                {
                    "id": "block-fix-1",
                    "title": "Исправить текст в блоке",
                    "reason": "Изменения: " + ", ".join(reasons) + ".",
                    "selector": sel,
                    "action": "set_text",
                    "value": fixed,
                }
            ]
        return [
            {
                "id": "block-fix-ok",
                "title": "Явных опечаток не найдено",
                "reason": "Можно чуть освежить формулировку, чтобы читалась короче.",
                "selector": sel,
                "action": "set_text",
                "value": text.rstrip(".") if len(text) < 40 and tag in ("h1", "h2", "h3", "button", "a") else text,
            }
        ]

    # kind == "improve_text"
    if tag in ("button", "a"):
        better = "Записаться бесплатно" if "далее" in text.lower() or "отправ" in text.lower() else "Узнать подробнее и записаться"
        return [
            {
                "id": "block-improve-btn",
                "title": f"Сделать призыв конкретнее: «{better}»",
                "reason": "Конкретный глагол на кнопке работает лучше общих слов вроде «Далее».",
                "selector": sel,
                "action": "set_text",
                "value": better,
            }
        ]
    if tag in ("h1", "h2", "h3"):
        better = f"{text}: просто и понятно" if len(text) < 28 else text[:46].rsplit(" ", 1)[0]
        return [
            {
                "id": "block-improve-head",
                "title": f"Обновить заголовок: «{better}»",
                "reason": "Заголовок сразу объясняет суть раздела без лишних слов.",
                "selector": sel,
                "action": "set_text",
                "value": better,
            }
        ]
    better_p = (text.rstrip(".") + ". Подходит для начинающих, запись занимает 1 минуту.") if text else "Короткий и понятный текст с пользой для посетителя."
    return [
        {
            "id": "block-improve-text",
            "title": "Сделать текст яснее и конкретнее",
            "reason": "Добавили понятную деталь для посетителя без канцелярита.",
            "selector": sel,
            "action": "set_text",
            "value": better_p[:240],
        }
    ]


def _sanitize_suggestion(raw: Any, idx: int) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    action = str(raw.get("action") or "").strip()
    if action not in ALLOWED_HINT_ACTIONS:
        return None
    title = _clean_text(raw.get("title"), 110)
    if not title:
        return None
    reason = _clean_text(raw.get("reason") or "", 180)
    selector = _clean_text(raw.get("selector") or "body", 180)
    val = raw.get("value")

    if action == "set_text":
        val = _clean_text(val, 300)
        if not val:
            return None
    elif action == "set_style":
        if not isinstance(val, dict):
            return None
        safe_style: Dict[str, str] = {}
        if "color" in val:
            safe_style["color"] = _clean_color(val["color"], "#0f172a")
        if "backgroundColor" in val:
            safe_style["backgroundColor"] = _clean_color(val["backgroundColor"], "#ffffff")
        if "fontSize" in val:
            fs = str(val["fontSize"]).strip()
            if re.match(r"^\d{2}px$", fs):
                safe_style["fontSize"] = fs
        if not safe_style:
            return None
        val = safe_style
    elif action == "set_attr":
        if not isinstance(val, dict) or val.get("attr") != "alt":
            return None
        val = {"attr": "alt", "val": _clean_text(val.get("val") or "Изображение", 120)}
    elif action == "add_block":
        sb = _sanitize_block(val)
        if not sb:
            return None
        val = sb

    return {
        "id": _clean_text(raw.get("id") or f"llm-hint-{idx}", 40),
        "title": title,
        "reason": reason,
        "selector": selector,
        "action": action,
        "value": val,
    }


def generate_hints(payload: Dict[str, Any], api_override: Optional[dict] = None) -> Dict[str, Any]:
    """
    Возвращает подсказки «Что можно улучшить» для всей страницы или выбранного блока.
    Правила работают всегда; если доступна LLM, добавляет её предложения.
    """
    kind = str(payload.get("kind") or "page_review").strip()
    block = payload.get("block") if isinstance(payload.get("block"), dict) else None
    blocks_summary = payload.get("blocks_summary") if isinstance(payload.get("blocks_summary"), list) else []

    hints_mode = str(payload.get("hints_mode") or "all").strip().lower()
    if kind == "page_review":
        rule_tips = _rule_based_page_hints(blocks_summary)
    else:
        rule_tips = _rule_based_block_hints(kind, block or {})

    # Быстрый режим: отдаём проверки по правилам мгновенно, не дожидаясь ИИ
    if hints_mode == "rules":
        return {
            "ok": True,
            "used_fallback": False,
            "source": "rules",
            "note": "Проверки по правилам (мгновенно)",
            "suggestions": rule_tips,
        }

    # Компактный промпт для быстрого ответа ИИ
    short_blocks = [
        {"sel": b.get("selector", ""), "tag": b.get("tag", ""), "txt": str(b.get("text", ""))[:70]}
        for b in blocks_summary[:10]
        if isinstance(b, dict)
    ]
    short_block = None
    if block:
        short_block = {
            "sel": block.get("selector", ""),
            "tag": block.get("tag", ""),
            "txt": str(block.get("text", ""))[:120],
            "color": block.get("color", ""),
            "bg": block.get("bgColor", ""),
        }
    sys_prompt = (
        "Веб-наставник. Верни ТОЛЬКО JSON: "
        '{"suggestions":[{"title":"...","reason":"...","selector":"...","action":"set_text|set_style|add_block","value":...}]}. '
        "До 2 коротких советов на русском, без длинного тире и HTML."
    )
    usr_prompt = f"Режим:{kind}. Блок:{short_block}. Страница:{short_blocks}"
    llm_res = _try_llm_json(
        sys_prompt,
        usr_prompt,
        api_override=api_override,
        num_predict=360,
        temperature=0.15,
        timeout=45,
        response_format=CONSTRUCTOR_HINTS_SCHEMA,
        required_keys=("suggestions",),
    )
    if llm_res and isinstance(llm_res.get("suggestions"), list):
        llm_tips: List[Dict[str, Any]] = []
        for i, raw_s in enumerate(llm_res["suggestions"][:3]):
            st = _sanitize_suggestion(raw_s, i)
            if st:
                st["id"] = "llm-" + st["id"]
                st["from_llm"] = True
                llm_tips.append(st)
        if llm_tips:
            if hints_mode == "llm":
                return {
                    "ok": True,
                    "used_fallback": False,
                    "source": "llm",
                    "note": "Подсказки ИИ и проверки правил",
                    "suggestions": llm_tips,
                }
            merged = (llm_tips + rule_tips)[:5]
            return {
                "ok": True,
                "used_fallback": False,
                "source": "all",
                "note": "Подсказки ИИ и проверки правил",
                "suggestions": merged,
            }

    if hints_mode == "llm":
        return {
            "ok": True,
            "used_fallback": True,
            "source": "llm_fallback",
            "note": "Показаны проверки по правилам (ИИ не успел ответить)",
            "suggestions": [],
        }

    return {
        "ok": True,
        "used_fallback": True,
        "source": "rules",
        "note": "Подсказки по правилам, ИИ не подключён",
        "suggestions": rule_tips,
    }


# Встроенный справочник (12 пунктов) для режима «Спросить ИИ» без LLM
FAQ_ENTRIES: List[Dict[str, Any]] = [
    {
        "keywords": ["форм", "запис", "заявк", "обратн"],
        "answer": "Чтобы добавить форму записи, откройте вкладку «Блок» и нажмите «Форма записи» внизу, или нажмите «Применить» прямо здесь. Форма появится на странице, и вы сможете отредактировать её заголовок и кнопку.",
        "proposed_change": {
            "label": "Добавить блок «Форма записи»",
            "selector": "body",
            "action": "add_block",
            "value": {
                "type": "form",
                "title": "Запись на занятие",
                "fields": ["Ваше имя", "Телефон или Telegram"],
                "button_text": "Отправить заявку",
                "color": "#0f172a",
                "bg_color": "#f8fafc",
            },
        },
    },
    {
        "keywords": ["кнопк", "заметн", "ярче", "контраст", "выдел"],
        "answer": "Чтобы кнопка стала заметнее, задайте ей контрастный фон (#0b67f5 или #009866), белый текст (#ffffff) и размер шрифта 16-17px. Выберите кнопку кликом в превью или нажмите «Применить» для выбранного блока.",
        "proposed_change": {
            "label": "Сделать выбранный блок контрастной синей кнопкой",
            "selector": "__SELECTED__",
            "action": "set_style",
            "value": {"backgroundColor": "#0b67f5", "color": "#ffffff", "fontSize": "17px"},
        },
    },
    {
        "keywords": ["контакт", "подвал", "футер", "телефон", "адрес"],
        "answer": "Контакты лучше разместить в подвале страницы: телефон, почта и город. Можно добавить готовый подвал кнопкой «Контакты» или нажать «Применить» ниже.",
        "proposed_change": {
            "label": "Добавить подвал с контактами",
            "selector": "body",
            "action": "add_block",
            "value": {
                "type": "footer",
                "text": "Контакты: +7 (3822) 55-12-34 · info@example.ru · г. Томск · 2026",
                "color": "#475569",
                "bg_color": "#f1f5f9",
            },
        },
    },
    {
        "keywords": ["цен", "тариф", "прайс", "карточк"],
        "answer": "Для цен и тарифов подойдёт блок карточек: 2-3 понятных варианта без перегрузки. Нажмите «Применить», чтобы добавить готовую секцию с тарифами.",
        "proposed_change": {
            "label": "Добавить секцию «Программы и цены»",
            "selector": "body",
            "action": "add_block",
            "value": {
                "type": "cards",
                "title": "Программы и цены",
                "items": [
                    {"title": "Базовый", "text": "Занятия в группе 2 раза в неделю.", "meta": "2 900 руб/мес"},
                    {"title": "Проектный", "text": "Групповые занятия и разбор с наставником.", "meta": "4 200 руб/мес"},
                ],
                "color": "#0f172a",
                "bg_color": "#ffffff",
            },
        },
    },
    {
        "keywords": ["цвет", "фон", "палитр"],
        "answer": "Кликните по нужному блоку в превью. На вкладке «Блок» выберите цвет текста и цвет фона. Держите хороший контраст: тёмный текст #0f172a на светлом фоне или белый текст на синем #0b67f5.",
        "proposed_change": None,
    },
    {
        "keywords": ["шрифт", "размер", "крупн", "мелк"],
        "answer": "Выберите блок кликом в превью и на вкладке «Блок» нажмите один из размеров: Мелкий (13px), Обычный (16px), Крупный (20px) или Заголовок (28px).",
        "proposed_change": None,
    },
    {
        "keywords": ["картинк", "фото", "изображ", "alt"],
        "answer": "Блок с местом под фото можно добавить на вкладке «Блок» кнопкой «Карточка с фото». Не забывайте заполнять описание alt, чтобы сайт был доступным.",
        "proposed_change": {
            "label": "Добавить блок с местом под фото",
            "selector": "body",
            "action": "add_block",
            "value": {
                "type": "image",
                "caption": "Фотография команды или процесса",
                "alt": "Фотография проекта",
                "color": "#334155",
                "bg_color": "#e2e8f0",
            },
        },
    },
    {
        "keywords": ["перемест", "выше", "ниже", "порядок", "двиг"],
        "answer": "Кликните по блоку в превью и используйте кнопки «Выше» и «Ниже» на вкладке «Блок». Блок поменяется местами с соседним элементом.",
        "proposed_change": None,
    },
    {
        "keywords": ["удал", "убрать", "дубл", "копир"],
        "answer": "Выберите блок кликом в превью: на вкладке «Блок» есть кнопки «Дублировать» и «Удалить». Если удалили лишнее, нажмите «Отменить» в шапке конструктора.",
        "proposed_change": None,
    },
    {
        "keywords": ["отмен", "сброс", "вернуть", "назад"],
        "answer": "В верхней полосе конструктора кнопка «Отменить» откатывает последнее действие, а «Сбросить» возвращает исходную страницу целиком.",
        "proposed_change": None,
    },
    {
        "keywords": ["задач", "сохран", "примен", "отправ", "черновик"],
        "answer": "Конструктор не ломает живой сайт напрямую. Нажмите «Черновик», чтобы сохранить работу в браузере, или «Отправить как задачу» внизу панели: правки уйдут в общий поток проверки человеком.",
        "proposed_change": None,
    },
    {
        "keywords": ["ошибк", "опечатк", "текст", "заголовок"],
        "answer": "Кликните по блоку и нажмите «Исправь ошибки» или «Предложи текст лучше» на вкладке «Блок». Проактивный список «Что можно улучшить» сверху тоже сам ищет опечатки и длинные заголовки.",
        "proposed_change": None,
    },
]


def answer_constructor_question(payload: Dict[str, Any], api_override: Optional[dict] = None) -> Dict[str, Any]:
    """
    Отвечает на свободный вопрос пользователя в чате «Спросить ИИ».
    Если ответ предполагает правку, возвращает proposed_change для подтверждения кнопкой «Применить».
    """
    question = _clean_text(payload.get("question") or "", 300)
    if not question:
        return {"ok": False, "error": "Напишите вопрос."}

    block = payload.get("block") if isinstance(payload.get("block"), dict) else None
    blocks_summary = payload.get("blocks_summary") if isinstance(payload.get("blocks_summary"), list) else []

    sys_prompt = (
        "Ты помощник визуального конструктора сайтов. Отвечай коротко и просто по-русски, без длинного тире. "
        'Верни ТОЛЬКО JSON: {"answer": "...", "proposed_change": null или '
        '{"label": "...", "selector": "...", "action": "set_text|set_style|add_block", "value": ...}}.'
    )
    usr_prompt = f"Вопрос: {question}. Выбранный блок: {block}. Структура страницы: {blocks_summary[:15]}"

    llm_res = _try_llm_json(
        sys_prompt,
        usr_prompt,
        api_override=api_override,
        num_predict=420,
        temperature=0.15,
        timeout=45,
        response_format=CONSTRUCTOR_ASK_SCHEMA,
        required_keys=("answer",),
    )
    if llm_res and llm_res.get("answer"):
        proposed = None
        if isinstance(llm_res.get("proposed_change"), dict):
            pc = llm_res["proposed_change"]
            st = _sanitize_suggestion(
                {
                    "id": "ask-change",
                    "title": pc.get("label") or "Применить правку",
                    "reason": "",
                    "selector": pc.get("selector") or (block.get("selector") if block else "body"),
                    "action": pc.get("action"),
                    "value": pc.get("value"),
                },
                0,
            )
            if st:
                proposed = {
                    "label": st["title"],
                    "selector": st["selector"],
                    "action": st["action"],
                    "value": st["value"],
                }
        return {
            "ok": True,
            "used_fallback": False,
            "note": "Ответ ИИ",
            "answer": _clean_text(llm_res["answer"], 600),
            "proposed_change": proposed,
        }

    # Фолбэк по встроенной справке
    low = question.lower()
    best_entry = None
    best_score = 0
    for entry in FAQ_ENTRIES:
        score = sum(1 for kw in entry["keywords"] if kw in low)
        if score > best_score:
            best_score = score
            best_entry = entry

    if best_entry:
        pc = best_entry.get("proposed_change")
        resolved_pc = None
        if isinstance(pc, dict):
            sel = pc.get("selector")
            if sel == "__SELECTED__":
                sel = block.get("selector") if (block and block.get("selector")) else None
            if sel:
                resolved_pc = {
                    "label": pc["label"],
                    "selector": sel,
                    "action": pc["action"],
                    "value": pc["value"],
                }
        return {
            "ok": True,
            "used_fallback": True,
            "note": "ИИ недоступен, ответ из встроенной справки",
            "answer": best_entry["answer"],
            "proposed_change": resolved_pc,
        }

    return {
        "ok": True,
        "used_fallback": True,
        "note": "ИИ недоступен, ответ из встроенной справки",
        "answer": (
            "В конструкторе можно кликнуть по любому блоку в превью и поменять его текст, цвета, размер или порядок. "
            "Ещё можно написать в «Чат с ИИ» просьбу на точечную правку: добавить кнопку, блок контактов или поменять цвет. "
            "Все правки отправляются как обычная задача на проверку."
        ),
        "proposed_change": None,
    }


# ======================================================================
# ЕДИНЫЙ ЧАТ КОНСТРУКТОРА, СТАТУС ИИ И ТОЧЕЧНЫЕ ОПЕРАЦИИ НАД БЛОКАМИ
# ======================================================================

FALLBACK_LABEL = "Ответ по шаблону, ИИ не подключён"
NO_NEW_SITE_REPLY = (
    "Создание нового сайта с нуля не входит в мои функции. "
    "Я могу отвечать на вопросы о текущем сайте и вносить точечные правки: "
    "добавить кнопку или блок, поменять текст, цвет, размер шрифта или удалить лишний блок."
)

ALLOWED_EDIT_OPS = {"add", "update", "remove", "move"}
ALLOWED_POSITIONS = {"end", "start", "after", "before"}
ALLOWED_MOVE_DIRS = {"up", "down"}
ALLOWED_STYLE_PROPS = {
    "color",
    "backgroundColor",
    "fontSize",
    "fontWeight",
    "textAlign",
    "borderRadius",
    "padding",
}
ALLOWED_FONT_WEIGHTS = {"400", "500", "600", "700", "normal", "bold"}
ALLOWED_TEXT_ALIGNS = {"left", "center", "right"}
FORBIDDEN_TARGETS = {"body", "html", "head", "script", "style", "iframe", "meta", "link", "*"}

SELECTOR_SAFE_RE = re.compile(r"^[a-zA-Z0-9_.\-#:\[\]=\x22\x27\s>~+()-]{1,200}$")
DANGEROUS_CONTENT_RE = re.compile(
    r"(<\s*script|<\s*iframe|<\s*object|<\s*embed|<\s*svg|javascript\s*:|vbscript\s*:|data\s*:\s*text/html|on[a-z]{2,20}\s*=|expression\s*\(|url\s*\()",
    re.I,
)
PX_VAL_RE = re.compile(r"^(\d{1,3})px$", re.I)
PADDING_VAL_RE = re.compile(r"^(\d{1,2})px(?:\s+(\d{1,2})px)?$", re.I)

_AI_STATUS_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_AI_STATUS_TTL = 8.0

RU_COLORS: List[Tuple[str, str, bool]] = [
    ("тёмно-зелён", "#14532d", True),
    ("темно-зелен", "#14532d", True),
    ("тёмно зелён", "#14532d", True),
    ("темно зелен", "#14532d", True),
    ("тёмно-син", "#1e3a8a", True),
    ("темно-син", "#1e3a8a", True),
    ("тёмно син", "#1e3a8a", True),
    ("темно син", "#1e3a8a", True),
    ("тёмно-сер", "#1e293b", True),
    ("темно-сер", "#1e293b", True),
    ("светло-сер", "#f1f5f9", False),
    ("светло-син", "#dbeafe", False),
    ("светло-зелён", "#dcfce7", False),
    ("светло-зелен", "#dcfce7", False),
    ("зелён", "#15803d", True),
    ("зелен", "#15803d", True),
    ("син", "#0b67f5", True),
    ("голуб", "#0284c7", True),
    ("бирюз", "#0d9488", True),
    ("красн", "#dc2626", True),
    ("бордов", "#881337", True),
    ("оранжев", "#ea580c", True),
    ("жёлт", "#facc15", False),
    ("желт", "#facc15", False),
    ("чёрн", "#0f172a", True),
    ("черн", "#0f172a", True),
    ("бел", "#ffffff", False),
    ("сер", "#475569", True),
    ("фиолетов", "#6d28d9", True),
    ("розов", "#db2777", True),
]

NEW_SITE_TRIGGERS = (
    "собери сайт",
    "собери новый сайт",
    "собери страницу",
    "собери новую страницу",
    "собери лендинг",
    "сгенерируй сайт",
    "сгенерируй страницу",
    "сгенерируй лендинг",
    "создай сайт",
    "создай новый сайт",
    "создай страницу",
    "создай новую страницу",
    "создай лендинг",
    "сделай сайт",
    "сделай новый сайт",
    "сделай лендинг",
    "лендинг для",
    "сайт для",
    "новый сайт с нуля",
    "страницу с нуля",
)


def _is_new_site_request(text: str) -> bool:
    low = (text or "").lower()
    if "кнопк" in low or "блок " in low:
        return False
    return any(t in low for t in NEW_SITE_TRIGGERS)


def _probe_http_alive(url: str, timeout: float = 1.5) -> bool:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 500
    except urllib.error.HTTPError as e:
        return 200 <= e.code < 500
    except Exception:
        return False


def get_constructor_ai_status(
    api_override: Optional[dict] = None,
    bypass_cache: bool = False,
) -> Dict[str, Any]:
    """Честный статус ИИ для конструктора: подключён / не подключён и модель из .env."""
    cfg = model_config(api_override)
    base_url = cfg.get("LLM_BASE_URL", "").strip()
    model = ollama_agent.normalize_model(cfg.get("LLM_MODEL"))
    api_key = cfg.get("LLM_API_KEY", "").strip()
    cache_key = f"{base_url}|{model}|{bool(api_key)}"
    now = time.time()
    if not bypass_cache:
        cached = _AI_STATUS_CACHE.get(cache_key)
        if cached and now - cached[0] < _AI_STATUS_TTL:
            return dict(cached[1])

    if not base_url or not _can_try_llm(cfg):
        res = {
            "ok": True,
            "connected": False,
            "mode": "template",
            "provider": "none",
            "model": model if base_url else "",
            "label": "ИИ не подключён (режим шаблонов)",
            "reason": "В .env не задан адрес LLM_BASE_URL или ключ",
        }
        _AI_STATUS_CACHE[cache_key] = (now, res)
        return dict(res)

    low_base = base_url.lower()
    is_local_ollama = "localhost:11434" in low_base or "127.0.0.1:11434" in low_base
    is_local_http = "localhost" in low_base or "127.0.0.1" in low_base

    if is_local_ollama:
        probe_url = ollama_agent.tags_endpoint(base_url) or "http://127.0.0.1:11434/api/tags"
        alive = _probe_http_alive(probe_url, timeout=1.5)
        res = {
            "ok": True,
            "connected": alive,
            "mode": "ai" if alive else "template",
            "provider": "ollama",
            "model": model,
            "label": f"ИИ подключён ({model})" if alive else "ИИ не подключён (режим шаблонов)",
            "reason": "" if alive else "Локальная Ollama не отвечает",
        }
    elif is_local_http:
        probe_url = base_url.rstrip("/") + "/models"
        alive = _probe_http_alive(probe_url, timeout=1.5)
        res = {
            "ok": True,
            "connected": alive,
            "mode": "ai" if alive else "template",
            "provider": "openai_compat",
            "model": model,
            "label": f"ИИ подключён ({model})" if alive else "ИИ не подключён (режим шаблонов)",
            "reason": "" if alive else "Локальный LLM-сервер не отвечает",
        }
    else:
        res = {
            "ok": True,
            "connected": False,
            "mode": "template",
            "provider": "none",
            "model": model,
            "label": "ИИ не подключён (режим шаблонов)",
            "reason": "Поддерживается только локальная Ollama (http://127.0.0.1:11434)",
        }

    _AI_STATUS_CACHE[cache_key] = (now, res)
    return dict(res)



# Схема ответа чата конструктора для Ollama (format = JSON Schema).
# С format="json" qwen3:4b часто просто повторяет входной JSON или зацикливается
# (Ollama отвечает 500 "token repeat limit reached"), и чат уходил в шаблоны.
_CHAT_TEXT = {"type": "string"}
CONSTRUCTOR_CHAT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intent", "reply"],
    "properties": {
        "intent": {"type": "string", "enum": ["question", "edit"]},
        "reply": _CHAT_TEXT,
        "operations": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["op", "target_selector", "summary"],
                "properties": {
                    "op": {"type": "string", "enum": ["add", "update", "remove", "move"]},
                    "target_selector": _CHAT_TEXT,
                    "summary": _CHAT_TEXT,
                    "text": _CHAT_TEXT,
                    "position": {"type": "string", "enum": ["end", "start", "after", "before"]},
                    "direction": {"type": "string", "enum": ["up", "down"]},
                    "style": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {"color": _CHAT_TEXT, "backgroundColor": _CHAT_TEXT, "fontSize": _CHAT_TEXT},
                    },
                    "block": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "type": _CHAT_TEXT, "text": _CHAT_TEXT, "color": _CHAT_TEXT,
                            "bg_color": _CHAT_TEXT, "title": _CHAT_TEXT,
                        },
                    },
                },
            },
        },
    },
}

_CHAT_SCHEMA_HINT = (
    "\nЕсли intent=question: operations=[] (пустой список), а в reply дай содержательный ответ "
    "на вопрос по этим блокам, не повторяй сам вопрос."
)


def _looks_like_echo(parsed: Any) -> bool:
    """Модель вернула копию входных данных, а не ответ."""
    return isinstance(parsed, dict) and "blocks_summary" in parsed and "intent" not in parsed and "reply" not in parsed


def _call_llm_raw(
    system_prompt: str,
    user_prompt: str,
    cfg: Dict[str, str],
    num_predict: int = 700,
    temperature: float = 0.1,
    timeout: int = 30,
    response_format: Any = "json",
) -> Optional[str]:
    base_url = cfg.get("LLM_BASE_URL", "").strip()
    if not ("localhost" in base_url.lower() or "127.0.0.1" in base_url.lower()):
        return None
    model = ollama_agent.normalize_model(cfg.get("LLM_MODEL"))
    api_key = cfg.get("LLM_API_KEY", "").strip() or "ollama"

    ollama_url = ollama_agent.endpoint(base_url)
    if ollama_url and ("localhost:11434" in ollama_url or "127.0.0.1:11434" in ollama_url):
        payload = {
            "model": model,
            "stream": False,
            "think": False,
            "format": response_format,
            "options": {"temperature": temperature, "num_predict": num_predict},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            ollama_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        return str((raw.get("message") or {}).get("content") or "")

    parts = urllib.parse.urlsplit(base_url)
    if parts.scheme.lower() == "http" and parts.hostname in {"127.0.0.1", "localhost"}:
        netloc = f"{parts.hostname}:{parts.port}" if parts.port is not None else parts.hostname
        endpoint = urllib.parse.urlunsplit(("http", netloc, "/v1/chat/completions", "", ""))
    else:
        return None
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": num_predict,
        "response_format": ({"type": "json_object"} if response_format == "json" else {"type": "json_schema", "json_schema": {"name": "constructor_chat", "schema": response_format}}),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 422):
            payload.pop("response_format", None)
            req2 = urllib.request.Request(
                endpoint,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req2, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
        else:
            raise
    choices = raw.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return str(msg.get("content") or "")


def _try_llm_json_with_repair(
    system_prompt: str,
    user_prompt: str,
    schema_hint: str,
    api_override: Optional[dict] = None,
    num_predict: int = 700,
    temperature: float = 0.1,
    timeout: int = 30,
    response_format: Any = "json",
) -> Tuple[Optional[dict], str]:
    """Запрашивает JSON у модели; при битом JSON делает один ретрай-ремонт."""
    cfg = model_config(api_override)
    if not _can_try_llm(cfg):
        return None, "ИИ не настроен"
    try:
        first_text = _call_llm_raw(
            system_prompt,
            user_prompt,
            cfg,
            num_predict=num_predict,
            temperature=temperature,
            timeout=timeout,
            response_format=response_format,
        )
    except Exception as e:
        return None, f"Модель недоступна: {e}"

    if first_text:
        try:
            parsed = _extract_json_block(first_text)
            if isinstance(parsed, dict) and not _looks_like_echo(parsed):
                return parsed, ""
        except Exception:
            pass

    repair_prompt = (
        f"Твой прошлый ответ не является валидным JSON.\n"
        f"Схема: {schema_hint}\n"
        f"Исходный ответ: {(first_text or '')[:600]}\n"
        "Верни ТОЛЬКО исправленный валидный JSON без пояснений."
    )
    try:
        second_text = _call_llm_raw(
            "Ты исправляешь формат ответа. Верни строго один валидный JSON-объект.",
            repair_prompt,
            cfg,
            num_predict=num_predict,
            temperature=0.05,
            timeout=timeout,
            response_format=response_format,
        )
        if second_text:
            parsed2 = _extract_json_block(second_text)
            if isinstance(parsed2, dict) and not _looks_like_echo(parsed2):
                return parsed2, ""
    except Exception as e:
        return None, f"Ошибка при повторе JSON: {e}"

    return None, "Модель вернула некорректный JSON"


def _has_dangerous_content(val: Any) -> bool:
    if isinstance(val, str):
        return bool(DANGEROUS_CONTENT_RE.search(val))
    if isinstance(val, list):
        return any(_has_dangerous_content(x) for x in val)
    if isinstance(val, dict):
        return any(_has_dangerous_content(k) or _has_dangerous_content(v) for k, v in val.items())
    return False


def _sanitize_selector(raw: Any, valid_selectors: Optional[set] = None, has_selected: bool = False) -> str:
    sel = str(raw or "").strip()
    if not sel:
        return ""
    if sel == "__SELECTED__":
        return "__SELECTED__" if has_selected else ""
    if sel.lower() in FORBIDDEN_TARGETS:
        return ""
    if _has_dangerous_content(sel):
        return ""
    if not SELECTOR_SAFE_RE.match(sel):
        return ""
    if valid_selectors:
        return sel if sel in valid_selectors else ""
    return sel


def _sanitize_style_dict(raw_style: Any) -> Optional[Dict[str, str]]:
    if not isinstance(raw_style, dict):
        return None
    out: Dict[str, str] = {}
    for k, v in raw_style.items():
        key = str(k).strip()
        if key not in ALLOWED_STYLE_PROPS:
            continue
        if _has_dangerous_content(v):
            return None
        sval = str(v or "").strip()
        if key in ("color", "backgroundColor"):
            if HEX_COLOR_RE.match(sval):
                out[key] = sval.lower()
        elif key == "fontSize":
            m = PX_VAL_RE.match(sval)
            if m:
                px = max(10, min(64, int(m.group(1))))
                out[key] = f"{px}px"
        elif key == "fontWeight":
            if sval.lower() in ALLOWED_FONT_WEIGHTS:
                out[key] = sval.lower()
        elif key == "textAlign":
            if sval.lower() in ALLOWED_TEXT_ALIGNS:
                out[key] = sval.lower()
        elif key == "borderRadius":
            m = PX_VAL_RE.match(sval)
            if m:
                px = max(0, min(40, int(m.group(1))))
                out[key] = f"{px}px"
        elif key == "padding":
            m = PADDING_VAL_RE.match(sval)
            if m:
                p1 = max(0, min(64, int(m.group(1))))
                if m.group(2) is not None:
                    p2 = max(0, min(64, int(m.group(2))))
                    out[key] = f"{p1}px {p2}px"
                else:
                    out[key] = f"{p1}px"
    return out


def _sanitize_operation(
    raw: Any,
    valid_selectors: Optional[set] = None,
    has_selected: bool = False,
) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    if _has_dangerous_content(raw):
        return None

    op = str(raw.get("op", "")).strip().lower()
    if op not in ALLOWED_EDIT_OPS:
        return None

    summary = _clean_text(raw.get("summary") or "", 140)

    if op == "add":
        block = _sanitize_block(raw.get("block"))
        if not block:
            return None
        pos = str(raw.get("position") or "end").strip().lower()
        if pos not in ALLOWED_POSITIONS:
            pos = "end"
        target = ""
        if pos in ("after", "before"):
            target = _sanitize_selector(raw.get("target_selector"), valid_selectors, has_selected)
            if not target:
                pos = "end"
        return {
            "op": "add",
            "block": block,
            "position": pos,
            "target_selector": target,
            "summary": summary or f"Добавлен блок ({block['type']})",
        }

    if op == "update":
        target = _sanitize_selector(raw.get("target_selector"), valid_selectors, has_selected)
        if not target:
            return None
        out: Dict[str, Any] = {
            "op": "update",
            "target_selector": target,
            "summary": summary or f"Обновлён блок {target}",
        }
        has_any = False
        if "text" in raw and raw["text"] is not None:
            txt = _clean_text(raw["text"], 400)
            if txt:
                out["text"] = txt
                has_any = True
        if "style" in raw and raw["style"] is not None:
            st = _sanitize_style_dict(raw["style"])
            if st is None:
                return None
            if st:
                out["style"] = st
                has_any = True
        if "attr" in raw and isinstance(raw["attr"], dict):
            attr_out: Dict[str, str] = {}
            for ak, av in raw["attr"].items():
                ak_s = str(ak).strip().lower()
                av_s = _clean_text(av, 240)
                if ak_s == "href":
                    if av_s and not av_s.lower().startswith(("javascript:", "data:", "vbscript:")):
                        attr_out["href"] = av_s
                elif ak_s == "alt":
                    attr_out["alt"] = av_s
            if attr_out:
                out["attr"] = attr_out
                has_any = True
        if not has_any:
            return None
        return out

    if op == "remove":
        target = _sanitize_selector(raw.get("target_selector"), valid_selectors, has_selected)
        if not target:
            return None
        return {
            "op": "remove",
            "target_selector": target,
            "summary": summary or f"Удалён блок {target}",
        }

    if op == "move":
        target = _sanitize_selector(raw.get("target_selector"), valid_selectors, has_selected)
        if not target:
            return None
        direction = str(raw.get("direction") or "").strip().lower()
        if direction not in ALLOWED_MOVE_DIRS:
            return None
        return {
            "op": "move",
            "target_selector": target,
            "direction": direction,
            "summary": summary or f"Перемещён блок ({'вверх' if direction == 'up' else 'вниз'})",
        }

    return None


def validate_operations(
    raw_ops: Any,
    blocks_summary: Optional[List[Dict[str, Any]]] = None,
    has_selected: bool = False,
) -> Tuple[List[Dict[str, Any]], int]:
    if not isinstance(raw_ops, list):
        return [], 0
    valid_selectors: Optional[set] = None
    if isinstance(blocks_summary, list) and len(blocks_summary) > 0:
        valid_selectors = {
            str(b.get("selector", "")).strip()
            for b in blocks_summary
            if isinstance(b, dict) and str(b.get("selector", "")).strip()
        }
    valid_ops: List[Dict[str, Any]] = []
    rejected = 0
    for item in raw_ops[:12]:
        clean = _sanitize_operation(item, valid_selectors=valid_selectors, has_selected=has_selected)
        if clean:
            valid_ops.append(clean)
        else:
            rejected += 1
    return valid_ops, rejected


def _extract_color_from_text(text: str) -> Optional[Tuple[str, bool]]:
    m_hex = re.search(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", text)
    if m_hex:
        hx = "#" + m_hex.group(1).lower()
        rgb = _parse_rgb(hx)
        is_dark = (_rel_luminance(rgb) < 0.35) if rgb else True
        return hx, is_dark
    low = text.lower()
    for key, hx, is_dark in RU_COLORS:
        if key in low:
            return hx, is_dark
    return None


def _extract_quoted_text(text: str) -> str:
    for pat in (r"«([^»]{1,120})»", r"\"([^\"]{1,120})\"", r"'([^']{1,120})'"):
        m = re.search(pat, text)
        if m:
            return _clean_text(m.group(1), 120)
    return ""


def _find_block_by_role(
    blocks_summary: List[Dict[str, Any]],
    role: str,
    selected: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not blocks_summary:
        return selected if isinstance(selected, dict) and selected.get("selector") else None

    if role == "heading":
        for tag in ("h1", "h2", "h3"):
            for b in blocks_summary:
                if str(b.get("tag", "")).lower() == tag:
                    return b
    elif role == "header":
        for b in blocks_summary:
            tag = str(b.get("tag", "")).lower()
            sel = str(b.get("selector", "")).lower()
            if tag in ("header", "section") or "hero" in sel or "header" in sel:
                return b
        return _find_block_by_role(blocks_summary, "heading", selected)
    elif role == "button":
        for b in blocks_summary:
            tag = str(b.get("tag", "")).lower()
            if tag == "button" or (tag == "a" and "button" in str(b.get("selector", "")).lower()):
                return b
    elif role == "footer":
        for b in blocks_summary:
            tag = str(b.get("tag", "")).lower()
            txt = str(b.get("text", "")).lower()
            if tag == "footer" or "контакт" in txt or "+7" in txt:
                return b
    elif role == "form":
        for b in blocks_summary:
            if str(b.get("tag", "")).lower() == "form":
                return b
    elif role == "image":
        for b in blocks_summary:
            if str(b.get("tag", "")).lower() in ("img", "figure"):
                return b
    elif role == "text":
        for b in blocks_summary:
            if str(b.get("tag", "")).lower() == "p" and len(str(b.get("text", ""))) > 15:
                return b
    elif role == "reviews":
        for b in blocks_summary:
            txt = str(b.get("text", "")).lower()
            sel = str(b.get("selector", "")).lower()
            if "отзыв" in txt or "отзыв" in sel or "review" in sel:
                return b
    elif role == "cards":
        for b in blocks_summary:
            tag = str(b.get("tag", "")).lower()
            txt = str(b.get("text", "")).lower()
            if tag == "section" and ("программ" in txt or "цен" in txt or "тариф" in txt or "карточ" in txt):
                return b

    if isinstance(selected, dict) and selected.get("selector"):
        return selected
    return blocks_summary[0] if blocks_summary else None


def _fallback_chat(message: str,
    blocks_summary: List[Dict[str, Any]],
    selected: Optional[Dict[str, Any]],
    ai_status: Dict[str, Any],
    fallback_note: str = "", selected_elements: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Определение намерения (question / edit) и правки по правилам без модели."""
    msg = message.strip()
    low = msg.lower()
    has_sel = isinstance(selected, dict) and bool(selected.get("selector"))
    label = fallback_note or FALLBACK_LABEL

    def _resp(intent: str, reply: str, ops: Optional[List[Dict[str, Any]]] = None, rej: int = 0, proposed: Any = None) -> Dict[str, Any]:
        return {
            "ok": True,
            "intent": intent,
            "reply": reply,
            "operations": ops or [],
            "rejected_ops": rej,
            "proposed_change": proposed,
            "used_fallback": True,
            "fallback_label": label,
            "ai_status": ai_status,
        }

    # 1. Создание нового сайта не входит в функции конструктора
    if _is_new_site_request(msg):
        return _resp("question", NO_NEW_SITE_REPLY)

    # 2. Явный вопрос без команды на правку
    is_explicit_question = (
        msg.endswith("?")
        or low.startswith(("как ", "почему ", "зачем ", "что ", "где ", "подскажи", "объясни", "можно ли"))
    )
    edit_verbs = (
        "сделай", "добавь", "вставь", "поставь", "создай", "поменяй",
        "измени", "замени", "удали", "убери", "скрой", "перекрась",
        "увеличь", "уменьши", "подними", "опусти", "передвинь",
    )
    has_edit_verb = any(v in low for v in edit_verbs)

    if is_explicit_question and not has_edit_verb:
        faq = answer_constructor_question(
            {"question": msg, "blocks_summary": blocks_summary, "selected": selected},
            api_override=None,
        )
        return _resp("question", faq.get("answer") or "Опишите подробнее, что нужно сделать со страницей.", proposed=faq.get("proposed_change"))

    color_info = _extract_color_from_text(msg)
    quoted = _extract_quoted_text(msg)

    # 3a. Удаление блока
    if any(w in low for w in ("удали", "убери", "скрой")):
        target = None
        for kw, role in (
            ("отзыв", "reviews"),
            ("подвал", "footer"),
            ("футер", "footer"),
            ("контакт", "footer"),
            ("форм", "form"),
            ("кнопк", "button"),
            ("картинк", "image"),
            ("фото", "image"),
            ("карточ", "cards"),
            ("заголов", "heading"),
            ("текст", "text"),
            ("абзац", "text"),
        ):
            if kw in low:
                target = _find_block_by_role(blocks_summary, role, selected if kw not in ("отзыв", "форм") else None)
                break
        if target is None and has_sel:
            target = selected
        if target and target.get("selector"):
            raw_ops = [{
                "op": "remove",
                "target_selector": target["selector"],
                "summary": f"Удалён блок «{(target.get('text') or target.get('tag') or 'блок')[:40]}»",
            }]
            ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
            if ops:
                return _resp("edit", f"{ops[0]['summary']}. Можно отменить кнопкой ниже.", ops, rej)
        return _resp("question", "Не нашёл такой блок на странице. Кликните по нужному блоку в превью и напишите «удали этот блок».")

    # 3b-0. Превратить выделенный элемент/область в кнопку ("сделай это кнопкой")
    if has_sel and "кнопк" in low and any(w in low for w in ("сделай это", "сделай кнопк", "преврати", "оформи как", "сделай из этого")):
        bg = color_info[0] if color_info else "#0b67f5"
        fg = "#ffffff" if (not color_info or color_info[1]) else "#0f172a"
        targets = [s for s in (selected_elements or [selected]) if isinstance(s, dict) and s.get("selector")]
        raw_ops = []
        for idx_t, tgt in enumerate(targets[:5]):
            raw_ops.append({
                "op": "update",
                "target_selector": tgt["selector"],
                "style": {
                    "backgroundColor": bg,
                    "color": fg,
                    "padding": "10px 18px",
                    "borderRadius": "8px",
                    "fontWeight": "600",
                },
                "summary": f"Оформлено как кнопка ({tgt.get('tag') or 'блок'})",
            })
        ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
        if ops:
            cnt = len(ops)
            return _resp("edit", f"Оформил выделенный фрагмент как кнопку ({cnt} эл.). Можно отменить ниже.", ops, rej)

    # 3b. Добавить кнопку
    if "кнопк" in low and any(w in low for w in ("сделай", "добавь", "поставь", "создай", "вставь")):
        btn_text = quoted
        if not btn_text:
            m_btn = re.search(
                r"кнопк[уаиы]?\s+([А-Яа-яЁёA-Za-z0-9][А-Яа-яЁёA-Za-z0-9\s-]{0,35}?)(?:\s+(?:под|над|после|перед|в|на|с|для|цвета)\b|[.,!?]|$)",
                msg,
                re.I,
            )
            if m_btn:
                cand = m_btn.group(1).strip(" «»\"\'.,!?")
                if cand and cand.lower() not in ("новую", "большую", "яркую", "красивую"):
                    btn_text = cand[0].upper() + cand[1:]
        btn_text = _clean_text(btn_text or "Записаться", 40)
        bg = color_info[0] if color_info else "#0b67f5"
        fg = "#ffffff" if (not color_info or color_info[1]) else "#0f172a"
        pos = "end"
        target_sel = ""
        if any(w in low for w in ("под заголов", "после заголов")):
            h = _find_block_by_role(blocks_summary, "heading", None)
            if h and h.get("selector"):
                pos = "after"
                target_sel = h["selector"]
        elif any(w in low for w in ("в начал", "вверх", "наверх")):
            pos = "start"
        elif has_sel and any(w in low for w in ("под этим", "после этого", "рядом")):
            pos = "after"
            target_sel = "__SELECTED__"
        raw_ops = [{
            "op": "add",
            "block": {"type": "button", "text": btn_text, "color": fg, "bg_color": bg},
            "position": pos,
            "target_selector": target_sel,
            "summary": f"Добавлена кнопка «{btn_text}»",
        }]
        ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
        if ops:
            where_txt = " под заголовком" if pos == "after" and target_sel else ""
            return _resp("edit", f"Добавил кнопку «{btn_text}»{where_txt}.", ops, rej)

    # 3c. Добавить другой блок
    if any(w in low for w in ("добавь", "вставь", "создай", "поставь", "сделай блок")):
        add_blk = None
        blk_name = "блок"
        if any(w in low for w in ("контакт", "подвал", "футер")):
            add_blk = {
                "type": "footer",
                "text": "Контакты: +7 (3822) 55-12-34 · info@example.ru · г. Томск",
                "color": "#475569",
                "bg_color": "#f1f5f9",
            }
            blk_name = "блок с контактами"
        elif any(w in low for w in ("форм", "заявк", "обратн")):
            add_blk = {
                "type": "form",
                "title": quoted or "Запись на занятие",
                "fields": ["Ваше имя", "Телефон или Telegram"],
                "button_text": "Отправить заявку",
                "color": "#0f172a",
                "bg_color": "#f8fafc",
            }
            blk_name = "форму записи"
        elif any(w in low for w in ("карточ", "цен", "тариф", "программ", "услуг", "отзыв")):
            is_rev = "отзыв" in low
            add_blk = {
                "type": "cards",
                "title": quoted or ("Отзывы участников" if is_rev else "Программы и цены"),
                "items": (
                    [
                        {"title": "Анна, студентка", "text": "Понятные занятия и быстрая обратная связь.", "meta": "5/5"},
                        {"title": "Дмитрий", "text": "Собрал первый проект за месяц.", "meta": "5/5"},
                    ]
                    if is_rev
                    else [
                        {"title": "Базовый", "text": "Основные занятия и проверка практики", "meta": "Бесплатно"},
                        {"title": "Продвинутый", "text": "Проекты с наставником и разбор", "meta": "3 900 ₽"},
                    ]
                ),
                "color": "#0f172a",
                "bg_color": "#ffffff",
            }
            blk_name = "блок отзывов" if is_rev else "блок карточек"
        elif any(w in low for w in ("фото", "картинк", "изображ")):
            add_blk = {
                "type": "image",
                "alt": quoted or "Изображение",
                "caption": quoted or "Место для фотографии",
                "color": "#334155",
                "bg_color": "#f8fafc",
            }
            blk_name = "блок изображения"
        elif "заголов" in low:
            add_blk = {
                "type": "heading",
                "text": quoted or "Новый заголовок раздела",
                "color": color_info[0] if color_info else "#0f172a",
                "bg_color": "#ffffff",
            }
            blk_name = "заголовок"
        elif any(w in low for w in ("текст", "абзац")):
            add_blk = {
                "type": "text",
                "text": quoted or "Короткое описание преимуществ и условий участия.",
                "color": "#334155",
                "bg_color": "#ffffff",
            }
            blk_name = "текстовый блок"

        if add_blk:
            raw_ops = [{
                "op": "add",
                "block": add_blk,
                "position": "end",
                "target_selector": "",
                "summary": f"Добавлен {blk_name}",
            }]
            ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
            if ops:
                return _resp("edit", f"Добавил {blk_name} на страницу.", ops, rej)

    # 3d. Изменить цвет / фон
    if color_info and any(w in low for w in ("цвет", "фон", "поменяй", "измени", "сделай", "перекрась")):
        hx, is_dark = color_info
        role = "header"
        is_bg = True
        if any(w in low for w in ("шапк", "баннер", "герой", "header")):
            role = "header"
            is_bg = True
        elif "кнопк" in low:
            role = "button"
            is_bg = True
        elif any(w in low for w in ("подвал", "футер", "контакт")):
            role = "footer"
            is_bg = True
        elif "заголов" in low:
            role = "heading"
            is_bg = "фон" in low
        elif any(w in low for w in ("текст", "шрифт", "абзац")):
            role = "text"
            is_bg = "фон" in low
        elif has_sel:
            role = "selected"
            is_bg = "текст" not in low

        target = selected if role == "selected" else _find_block_by_role(blocks_summary, role, selected)
        if target and target.get("selector"):
            style: Dict[str, str] = {}
            if is_bg:
                style["backgroundColor"] = hx
                style["color"] = "#ffffff" if is_dark else "#0f172a"
            else:
                style["color"] = hx
            raw_ops = [{
                "op": "update",
                "target_selector": target["selector"],
                "style": style,
                "summary": f"Изменён цвет ({hx})",
            }]
            ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
            if ops:
                return _resp("edit", f"Поменял цвет на {hx}.", ops, rej)

    # 3e. Изменить размер шрифта
    if any(w in low for w in ("крупн", "больш", "увелич", "мельч", "меньш", "уменьш")) and any(
        w in low for w in ("текст", "шрифт", "заголов", "кнопк", "букв")
    ):
        bigger = any(w in low for w in ("крупн", "больш", "увелич"))
        role = "heading" if "заголов" in low else ("button" if "кнопк" in low else "text")
        target = _find_block_by_role(blocks_summary, role, selected)
        if target and target.get("selector"):
            cur_fs = str(target.get("fontSize") or "16px")
            m_px = re.search(r"(\d+)", cur_fs)
            base_px = int(m_px.group(1)) if m_px else (24 if role == "heading" else 16)
            new_px = max(12, min(48, base_px + (4 if bigger else -3)))
            raw_ops = [{
                "op": "update",
                "target_selector": target["selector"],
                "style": {"fontSize": f"{new_px}px"},
                "summary": f"Размер шрифта изменён на {new_px}px",
            }]
            ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
            if ops:
                return _resp("edit", f"Изменил размер шрифта на {new_px}px.", ops, rej)

    # 3f. Изменить текст заголовка / кнопки / блока
    if any(w in low for w in ("поменяй", "измени", "замени")) and any(
        w in low for w in ("заголов", "текст", "надпис", "назван")
    ):
        new_txt = quoted
        if not new_txt:
            m_na = re.search(r"\bна\s+(.{2,120})$", msg, re.I)
            if m_na:
                new_txt = _clean_text(m_na.group(1).strip(" «»\"\'"), 120)
        if new_txt:
            role = "heading" if "заголов" in low else ("button" if "кнопк" in low else "text")
            target = _find_block_by_role(blocks_summary, role, selected)
            if target and target.get("selector"):
                raw_ops = [{
                    "op": "update",
                    "target_selector": target["selector"],
                    "text": new_txt,
                    "summary": f"Текст изменён на «{new_txt[:40]}»",
                }]
                ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
                if ops:
                    return _resp("edit", f"Обновил текст на «{new_txt}».", ops, rej)

    # 3g. Переместить выбранный блок
    if any(w in low for w in ("подним", "выше", "вверх", "опуст", "ниже", "вниз")) and has_sel:
        direction = "up" if any(w in low for w in ("подним", "выше", "вверх")) else "down"
        raw_ops = [{
            "op": "move",
            "target_selector": "__SELECTED__",
            "direction": direction,
            "summary": f"Блок перемещён {'выше' if direction == 'up' else 'ниже'}",
        }]
        ops, rej = validate_operations(raw_ops, blocks_summary, has_sel)
        if ops:
            return _resp("edit", f"Переместил выбранный блок {'выше' if direction == 'up' else 'ниже'}.", ops, rej)

    # 4. Ответ из FAQ
    faq = answer_constructor_question(
        {"question": msg, "blocks_summary": blocks_summary, "selected": selected},
        api_override=None,
    )
    return _resp(
        "question",
        faq.get("answer") or "Могу ответить на вопрос о сайте или сделать точечную правку (например «сделай кнопку Записаться»).",
        proposed=faq.get("proposed_change"),
    )


def handle_constructor_chat(
    payload: Dict[str, Any],
    api_override: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Единый чат конструктора (POST /api/constructor/chat).
    Поддерживает два намерения: question (вопрос) и edit (точечная правка существующего сайта).
    Создание нового сайта с нуля не входит в функции конструктора.
    """
    message = _clean_text(payload.get("message") or payload.get("question") or "", 600)
    if not message:
        return {"ok": False, "error": "Введите сообщение для конструктора."}

    blocks_summary = payload.get("blocks_summary")
    if not isinstance(blocks_summary, list):
        blocks_summary = []
    raw_sel_list = payload.get("selected_elements")
    selected_elements = [
        item for item in (raw_sel_list if isinstance(raw_sel_list, list) else [])
        if isinstance(item, dict) and item.get("selector")
    ][:10]
    selected = payload.get("selected") if isinstance(payload.get("selected"), dict) else (selected_elements[0] if selected_elements else None)
    has_sel = bool((selected and selected.get("selector")) or selected_elements)
    history = payload.get("history") if isinstance(payload.get("history"), list) else []

    ai_status = get_constructor_ai_status(api_override=api_override)

    # Явный запрет на создание нового сайта с нуля
    if _is_new_site_request(message):
        used_fb = not ai_status.get("connected")
        return {
            "ok": True,
            "intent": "question",
            "reply": NO_NEW_SITE_REPLY,
            "operations": [],
            "rejected_ops": 0,
            "proposed_change": None,
            "used_fallback": used_fb,
            "fallback_label": FALLBACK_LABEL if used_fb else "",
            "ai_status": ai_status,
        }

    if not ai_status.get("connected"):
        return _fallback_chat(
            message=message,
            blocks_summary=blocks_summary,
            selected=selected,
            ai_status=ai_status,
            selected_elements=selected_elements,
        )

    compact_blocks = [
        {
            "selector": b.get("selector", ""),
            "tag": b.get("tag", ""),
            "text": _clean_text(b.get("text", ""), 60),
            "color": b.get("color", ""),
            "bgColor": b.get("bgColor", ""),
            "fontSize": b.get("fontSize", ""),
        }
        for b in blocks_summary[:20]
        if isinstance(b, dict) and b.get("selector")
    ]
    compact_sel = (
        {
            "selector": selected.get("selector", ""),
            "tag": selected.get("tag", ""),
            "text": _clean_text(selected.get("text", ""), 80),
            "selected_elements": [
                {
                    "selector": item.get("selector", ""),
                    "tag": item.get("tag", ""),
                    "text": _clean_text(item.get("text", ""), 60),
                }
                for item in selected_elements[:8]
            ],
        }
        if has_sel and selected
        else None
    )
    compact_hist = [
        {"role": str(m.get("role", "user")), "text": _clean_text(m.get("text", ""), 140)}
        for m in history[-4:]
        if isinstance(m, dict) and m.get("text")
    ]

    schema_hint = '{"intent":"question"|"edit","reply":"текст на русском","operations":[...]}'
    sys_prompt = (
        "Ты помощник конструктора существующего сайта. Верни СТРОГО один JSON-объект без markdown.\n"
        "Ты НЕ создаёшь новый сайт с нуля. Если пользователь просит создать новый сайт, верни intent=question и вежливо объясни, что это не твоя функция.\n"
        "Определи intent:\n"
        "- question: вопрос или просьба совета без изменения страницы.\n"
        "- edit: точечная правка текущей страницы (добавить кнопку/блок, поменять цвет/текст/размер, удалить/переместить блок).\n\n"
        "Схема JSON:\n"
        "1) question: {\"intent\":\"question\",\"reply\":\"короткий ответ на русском\"}\n"
        "2) edit: {\"intent\":\"edit\",\"reply\":\"что сделано\",\"operations\":[...]}\n"
        "   Операции:\n"
        "   - {\"op\":\"add\",\"position\":\"end\"|\"start\"|\"after\"|\"before\",\"target_selector\":\"селектор из списка или ''\",\"block\":{\"type\":\"button\"|\"heading\"|\"text\"|\"cards\"|\"form\"|\"footer\"|\"image\"|\"hero\",...},\"summary\":\"...\"}\n"
        "   - {\"op\":\"update\",\"target_selector\":\"селектор из списка\",\"text\":\"опц\",\"style\":{\"color\":\"#hex\",\"backgroundColor\":\"#hex\",\"fontSize\":\"18px\"},\"summary\":\"...\"}\n"
        "   - {\"op\":\"remove\",\"target_selector\":\"селектор из списка\",\"summary\":\"...\"}\n"
        "   - {\"op\":\"move\",\"target_selector\":\"селектор из списка\",\"direction\":\"up\"|\"down\",\"summary\":\"...\"}\n"
        "   Запрещён HTML/JS. Селекторы бери ТОЛЬКО из blocks_summary.\n\n"
        "Пример edit: {\"intent\":\"edit\",\"reply\":\"Добавил кнопку Записаться под заголовком.\",\"operations\":[{\"op\":\"add\",\"position\":\"after\",\"target_selector\":\"h1\",\"block\":{\"type\":\"button\",\"text\":\"Записаться\",\"color\":\"#ffffff\",\"bg_color\":\"#0b67f5\"},\"summary\":\"Добавлена кнопка «Записаться»\"}]}"
    )
    usr_prompt = json.dumps(
        {
            "message": message,
            "selected": compact_sel,
            "blocks_summary": compact_blocks,
            "history": compact_hist,
        },
        ensure_ascii=False,
    )

    llm_res, err = _try_llm_json_with_repair(
        sys_prompt + _CHAT_SCHEMA_HINT,
        usr_prompt,
        schema_hint=schema_hint,
        api_override=api_override,
        num_predict=700,
        temperature=0.1,
        timeout=60,
        response_format=CONSTRUCTOR_CHAT_SCHEMA,
    )
    if not llm_res:
        ai_down = dict(ai_status)
        if "недоступна" in err.lower():
            ai_down["connected"] = False
            ai_down["mode"] = "template"
            ai_down["label"] = "ИИ не подключён (режим шаблонов)"
        note = FALLBACK_LABEL if not ai_down.get("connected") else f"Ответ по шаблону ({err})"
        return _fallback_chat(
            message=message,
            blocks_summary=blocks_summary,
            selected=selected,
            ai_status=ai_down,
            fallback_note=note,
        )

    intent = str(llm_res.get("intent") or "question").strip().lower()
    if intent == "generate":
        return {
            "ok": True,
            "intent": "question",
            "reply": NO_NEW_SITE_REPLY,
            "operations": [],
            "rejected_ops": 0,
            "proposed_change": None,
            "used_fallback": False,
            "fallback_label": "",
            "ai_status": ai_status,
        }
    if intent not in ("question", "edit"):
        intent = "edit" if (isinstance(llm_res.get("operations"), list) and llm_res["operations"]) else "question"

    reply = _clean_text(llm_res.get("reply") or llm_res.get("answer") or "", 900)

    if intent == "edit":
        raw_ops = llm_res.get("operations")
        ops, rejected = validate_operations(raw_ops, blocks_summary=blocks_summary, has_selected=has_sel)
        if not ops and rejected > 0:
            return {
                "ok": False,
                "error": "Операции отклонены проверкой безопасности (недопустимые теги, свойства или селектор).",
                "intent": "edit",
                "operations": [],
                "rejected_ops": rejected,
                "used_fallback": False,
                "fallback_label": "",
                "ai_status": ai_status,
            }
        if not ops:
            return {
                "ok": True,
                "intent": "question",
                "reply": reply or "Не удалось подобрать точную правку. Уточните, какой блок нужно изменить.",
                "operations": [],
                "rejected_ops": rejected,
                "proposed_change": None,
                "used_fallback": False,
                "fallback_label": "",
                "ai_status": ai_status,
            }
        return {
            "ok": True,
            "intent": "edit",
            "reply": reply or "Правка применена.",
            "operations": ops,
            "rejected_ops": rejected,
            "proposed_change": None,
            "used_fallback": False,
            "fallback_label": "",
            "ai_status": ai_status,
        }

    return {
        "ok": True,
        "intent": "question",
        "reply": reply or "Уточните ваш вопрос по странице.",
        "operations": [],
        "rejected_ops": 0,
        "proposed_change": None,
        "used_fallback": False,
        "fallback_label": "",
        "ai_status": ai_status,
    }
