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
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from backend.llm_service import _call_openai_compat, _extract_json_block, load_env_config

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
    """Проверяем, задан ли ключ или локальный Ollama-адрес."""
    if cfg.get("LLM_API_KEY", "").strip():
        return True
    base = cfg.get("LLM_BASE_URL", "").strip().lower()
    if "localhost" in base or "127.0.0.1" in base:
        return True
    return False


def _try_llm_json(
    system_prompt: str,
    user_prompt: str,
    api_override: Optional[dict] = None,
    num_predict: int = 500,
    temperature: float = 0.15,
    timeout: int = 25,
) -> Optional[dict]:
    """Пробуем запросить JSON у настроенной LLM; при любой ошибке возвращаем None."""
    cfg = load_env_config()
    if isinstance(api_override, dict):
        if api_override.get("api_key"):
            cfg["LLM_API_KEY"] = str(api_override["api_key"]).strip()
        if api_override.get("base_url"):
            cfg["LLM_BASE_URL"] = str(api_override["base_url"]).strip()
        if api_override.get("model"):
            cfg["LLM_MODEL"] = str(api_override["model"]).strip()
    if not _can_try_llm(cfg):
        return None
    api_key = cfg.get("LLM_API_KEY", "").strip() or "ollama"
    base_url = cfg.get("LLM_BASE_URL", "").strip()
    model = cfg.get("LLM_MODEL", "").strip() or "qwen3:4b"
    # Для локального Ollama используем /api/chat с think=False и format="json" (быстро на qwen3)
    if ("localhost:11434" in base_url or "127.0.0.1:11434" in base_url):
        ollama_url = base_url.split("/v1")[0].rstrip("/") + "/api/chat"
        payload = {
            "model": model,
            "stream": False,
            "think": False,
            "format": "json",
            "options": {"temperature": temperature, "num_predict": num_predict},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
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
            if isinstance(res, dict):
                return res
        except Exception:
            return None
        return None

    try:
        res = _call_openai_compat(system_prompt, user_prompt, api_key, base_url, model, raw_text=False)
        if isinstance(res, dict):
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
        timeout=25,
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
        "note": "ИИ недоступен, подсказки по правилам",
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
        timeout=25,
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
            "Ещё можно добавить новый блок (форму записи, цены, контакты) или собрать страницу с нуля на вкладке «Собрать с ИИ». "
            "Все правки отправляются как обычная задача на проверку."
        ),
        "proposed_change": None,
    }
