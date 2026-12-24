"""Загрузка изображений из чата в папку сайта: assets/uploads/."""

import re
import secrets
import threading
from pathlib import Path
from typing import Optional

from .git_ops import _run_git, build_git_author_args, ensure_workspace_initialized
from .sandbox import PRIMARY_SITE_SLUG, get_site_workspace_dir

UPLOAD_SUBDIR = "assets/uploads"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {".png": "png", ".jpg": "jpg", ".jpeg": "jpg", ".webp": "webp", ".gif": "gif", ".avif": "avif", ".bmp": "bmp"}
IMAGE_MIME = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "gif": "image/gif", "avif": "image/avif", "bmp": "image/bmp"}

UPLOAD_PATH_RE = re.compile(r"assets/uploads/[A-Za-z0-9_\-]+\.(?:png|jpg|jpeg|webp|gif|avif|bmp)", re.I)
_MARKER_RE = re.compile(r"\[Изображение:\s*(assets/uploads/[A-Za-z0-9_\-]+\.(?:png|jpg|jpeg|webp|gif|avif|bmp))\s*\|[^\]]*\]", re.I)
_LOCK = threading.Lock()

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


class UploadError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def detect_image_kind(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis", b"mif1"):
        return "avif"
    if data.startswith(b"BM") and len(data) >= 26:
        return "bmp"
    return ""


def sanitize_stem(original_name: str) -> str:
    base = str(original_name or "").replace("\\", "/").split("/")[-1]
    stem = base.rsplit(".", 1)[0] if "." in base else base
    out = []
    for ch in stem.lower():
        if ch in _CYR:
            out.append(_CYR[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
        else:
            out.append("-")
    clean = re.sub(r"-{2,}", "-", "".join(out)).strip("-_")
    return clean[:40].strip("-_") or "image"


def validate_image_upload(original_name: str, data: bytes) -> tuple[str, str]:
    """Возвращает (безопасный stem, расширение) либо бросает UploadError."""
    base = str(original_name or "").replace("\\", "/").split("/")[-1].strip()
    ext = ("." + base.rsplit(".", 1)[1].lower()) if "." in base else ""
    if ext not in ALLOWED_IMAGE_EXTS:
        raise UploadError("Можно загрузить только изображения PNG, JPG, JPEG, WEBP или GIF.", 400)
    if not data:
        raise UploadError("Файл изображения пустой.", 400)
    if len(data) > MAX_IMAGE_BYTES:
        raise UploadError("Изображение слишком большое (максимум 5 МБ).", 413)
    kind = detect_image_kind(data)
    if not kind:
        raise UploadError("Содержимое файла не соответствует формату изображения или файл повреждён.", 400)
    real_ext = ext[1:] if ALLOWED_IMAGE_EXTS.get(ext) == kind else kind
    return sanitize_stem(base), real_ext


def _uploads_dir(site_slug: str) -> Path:
    ws = get_site_workspace_dir(site_slug).resolve()
    target = ws / "assets" / "uploads"
    # Защита от симлинков и выхода за пределы папки сайта
    for part in (ws / "assets", target):
        if part.is_symlink():
            raise UploadError("Папка assets/uploads недоступна: обнаружена символическая ссылка.", 400)
    if not target.resolve().is_relative_to(ws):
        raise UploadError("Недопустимый путь для загрузки.", 400)
    if (ws / "assets").exists() and not (ws / "assets").is_dir():
        raise UploadError("В папке сайта «assets» — файл, а не папка. Переименуйте его.", 409)
    if target.exists() and not target.is_dir():
        raise UploadError("В папке сайта «assets/uploads» — файл, а не папка.", 409)
    return target


def _commit_upload(ws: Path, rel_path: str, original_name: str, author_name: Optional[str] = None) -> str:
    probe = _run_git(["rev-parse", "--show-toplevel"], ws)
    if probe.returncode != 0:
        return ""
    add = _run_git(["add", "-f", "--", rel_path], ws)
    if add.returncode != 0:
        raise UploadError("Не удалось добавить изображение в историю версий сайта.", 500)
    safe_name = re.sub(r"[\r\n]+", " ", str(original_name or ""))[:80]
    author_args = build_git_author_args(author_name) if author_name else [
        "-c", "user.name=Notamedia AI Guard", "-c", "user.email=agent@open-city.local",
    ]
    res = _run_git(
        [*author_args, "commit", "-m", f"Загружено изображение из чата: {safe_name}", "--", rel_path],
        ws,
    )
    if res.returncode != 0 and "nothing to commit" not in (res.stdout + res.stderr).lower():
        _run_git(["reset", "-q", "--", rel_path], ws)
        raise UploadError("Не удалось сохранить изображение в истории версий сайта.", 500)
    return _run_git(["rev-parse", "--short", "HEAD"], ws).stdout.strip()


def save_site_image(site_slug: str, original_name: str, data: bytes, author_name: Optional[str] = None) -> dict:
    stem, ext = validate_image_upload(original_name, data)
    with _LOCK:
        ensure_workspace_initialized(site_slug)
        ws = get_site_workspace_dir(site_slug).resolve()
        target_dir = _uploads_dir(site_slug)
        target_dir.mkdir(parents=True, exist_ok=True)
        for _ in range(20):
            filename = f"{stem}-{secrets.token_hex(3)}.{ext}"
            dest = target_dir / filename
            if not dest.exists():
                break
        else:
            raise UploadError("Не удалось подобрать имя файла.", 500)
        dest.write_bytes(data)
        rel_path = f"{UPLOAD_SUBDIR}/{filename}"
        try:
            commit = _commit_upload(ws, rel_path, original_name, author_name=author_name)
        except UploadError:
            dest.unlink(missing_ok=True)
            raise
    return {
        "path": rel_path,
        "url": f"/site/s/{site_slug}/live/{rel_path}",
        "name": str(original_name or "")[:120],
        "size": len(data),
        "mime": IMAGE_MIME[ALLOWED_IMAGE_EXTS["." + ext]],
        "commit": commit,
    }


def extract_upload_paths(text: str) -> list[str]:
    found = []
    for m in UPLOAD_PATH_RE.finditer(str(text or "")):
        p = m.group(0)
        if p not in found:
            found.append(p)
    return found


def task_upload_paths(task: dict) -> list[str]:
    parts = [task.get("source_message", ""), task.get("change", "")]
    for item in task.get("audit_log") or []:
        if isinstance(item, dict) and item.get("event_type") == "question_answered" and isinstance(item.get("details"), dict):
            parts.append(str(item["details"].get("answer", "")))
    return extract_upload_paths("\n".join(str(p or "") for p in parts))


def list_site_uploads(site_slug: str = PRIMARY_SITE_SLUG) -> list[str]:
    try:
        d = get_site_workspace_dir(site_slug) / "assets" / "uploads"
        if not d.is_dir():
            return []
        return sorted(
            f"{UPLOAD_SUBDIR}/{p.name}" for p in d.iterdir()
            if p.is_file() and not p.is_symlink() and UPLOAD_PATH_RE.fullmatch(f"{UPLOAD_SUBDIR}/{p.name}")
        )[:30]
    except OSError:
        return []


def image_prompt_note(task: dict, site_slug: str = PRIMARY_SITE_SLUG) -> str:
    paths = task_upload_paths(task)
    if not paths:
        return ""
    existing = set(list_site_uploads(site_slug))
    lines = []
    for p in paths:
        lines.append(f"- {p}" + ("" if p in existing else " (файла сейчас нет в папке сайта)"))
    return (
        "\nЗАГРУЖЕННЫЕ ПОЛЬЗОВАТЕЛЕМ ИЗОБРАЖЕНИЯ:\n" + "\n".join(lines) + "\n"
        "Каждый путь assets/uploads/... — это реальный файл картинки, уже сохранённый в папке сайта. "
        "Используй его напрямую: <img src=\"" + paths[0] + "\" alt=\"описание\"> (путь относительный от корня сайта, без ведущего «/»). "
        "Для адаптивности добавь стиль max-width: 100%; height: auto;. Если просят заполнить карточку или блок — "
        "width: 100%; height: 100%; object-fit: cover;. Не придумывай другие пути, не используй внешние URL и не вставляй base64.\n"
    )


def apply_demo_image_insert(task: dict, workspace_files: dict) -> dict | None:
    """Детерминированная вставка загруженного изображения для демо-агента (без LLM)."""
    paths = task_upload_paths(task)
    if not paths:
        return None
    html_targets = [f for f in (task.get("files") or []) if f in workspace_files and f.lower().endswith((".html", ".htm"))]
    if not html_targets:
        html_targets = [f for f in workspace_files if f.lower() in ("index.html", "index.htm")] or \
            [f for f in workspace_files if f.lower().endswith((".html", ".htm"))]
    if not html_targets:
        return None
    chosen = html_targets[0]
    content = workspace_files[chosen]
    request_text = f"{task.get('source_message', '')} {task.get('change', '')}".lower()
    fill = bool(re.search(r"карточк|заполн|фон|обложк|cover", request_text))
    blocks = []
    for p in paths:
        if p in content:
            continue
        style = "width: 100%; height: 100%; object-fit: cover;" if fill else "max-width: 100%; height: auto;"
        blocks.append(f'    <img src="{p}" alt="Изображение от заказчика" style="{style}" loading="lazy">')
    if not blocks:
        return None
    insert = "\n".join(blocks)
    low = content.lower()
    idx = low.rfind("</main>")
    if idx < 0:
        idx = low.rfind("</body>")
    if idx < 0:
        new_content = content + "\n" + insert + "\n"
    else:
        new_content = content[:idx] + insert + "\n" + content[idx:]
    return {
        "model_name": "Demo-Agent (локальный симулятор)",
        "summary": f"Вставил загруженное изображение ({', '.join(paths)}) в {chosen}.",
        "files": {chosen: new_content},
    }
