"""Вложения из чата агента (скрепка): загрузка, проверка, хранение и передача агенту."""

from __future__ import annotations

import shutil
import subprocess
import unicodedata
from pathlib import Path
from typing import Any

from .db import get_conn, now_str
from .sandbox import DATA_DIR, SITE_STAGING_DIR, get_site_workspace_dir

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES_PER_TASK = 3
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024
MAX_PENDING_PER_USER = 12

TEXT_EXTS = {".txt", ".md", ".json", ".csv", ".html", ".htm", ".css", ".js"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
ALLOWED_UPLOAD_TEXT = ", ".join(sorted(e[1:] for e in TEXT_EXTS))
ALLOWED_UPLOAD_IMAGES = ", ".join(sorted(e[1:] for e in IMAGE_EXTS))

# Сколько текста из файлов отдаём модели: контекст плана 3072 токена.
TEXT_CHARS_PER_FILE = 1200
TEXT_CHARS_TOTAL = 2400

UPLOADS_DIRNAME = "uploads"
ASSET_PREFIX = f"{UPLOADS_DIRNAME}/"


class AttachmentError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def uploads_root() -> Path:
    return DATA_DIR / "uploads"


def _attachment_dir(site_id: int, attachment_id: int) -> Path:
    return uploads_root() / f"site_{int(site_id)}" / str(int(attachment_id))


def safe_filename(raw: str) -> str:
    """Оставляет только имя файла без пути и опасных символов."""
    name = unicodedata.normalize("NFC", str(raw or "")).replace("\\", "/")
    name = name.rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*%')
    name = name.strip().strip(".")
    if not name:
        raise AttachmentError("Не удалось прочитать имя файла.")
    if len(name) > 100:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 100 - len(ext) - 1] + dot + ext) if dot else name[:100]
    return name


def _sniff_image(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _decode_text(data: bytes) -> str:
    if b"\x00" in data:
        raise AttachmentError("Файл не похож на текстовый.")
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AttachmentError("Текстовый файл должен быть в кодировке UTF-8.")


def inspect_upload(filename: str, data: bytes) -> dict[str, Any]:
    """Проверяет тип, размер и содержимое файла. Возвращает имя, вид и mime."""
    name = safe_filename(filename)
    ext = Path(name).suffix.lower()
    if ext == ".svg":
        raise AttachmentError(
            "SVG-файлы не принимаются из соображений безопасности. "
            "Прикрепите картинку в PNG, JPG, GIF или WebP."
        )
    if ext not in TEXT_EXTS and ext not in IMAGE_EXTS:
        raise AttachmentError(
            f"Файл «{name}» не поддерживается. Можно прикрепить текст "
            f"({ALLOWED_UPLOAD_TEXT}) или картинку ({ALLOWED_UPLOAD_IMAGES}).",
            415,
        )
    if not data:
        raise AttachmentError(f"Файл «{name}» пустой.")
    if len(data) > MAX_FILE_BYTES:
        raise AttachmentError(f"Файл «{name}» больше 2 МБ.", 413)
    if ext in IMAGE_EXTS:
        kind = _sniff_image(data)
        expected = "jpg" if ext in (".jpg", ".jpeg") else ext[1:]
        if kind != expected:
            raise AttachmentError(
                f"Содержимое файла «{name}» не совпадает с его расширением."
            )
        mime = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "gif": "image/gif",
            "webp": "image/webp",
        }[kind]
        return {"name": name, "kind": "image", "mime": mime, "text": None}
    text = _decode_text(data)
    return {"name": name, "kind": "text", "mime": "text/plain", "text": text}


def _row_to_attachment(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "site_id": int(row["site_id"]),
        "task_id": int(row["task_id"]) if row["task_id"] is not None else None,
        "user_id": int(row["user_id"]) if row["user_id"] is not None else None,
        "name": row["original_name"],
        "kind": row["kind"],
        "mime": row["mime_type"],
        "size": int(row["size_bytes"]),
        "site_path": row["site_path"] or "",
        "created_at": row["created_at"],
    }


def public_attachment(att: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": att["id"],
        "name": att["name"],
        "kind": att["kind"],
        "size": att["size"],
        "site_path": att["site_path"],
        "task_id": att["task_id"],
    }


def get_attachment(attachment_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM task_attachments WHERE id = ?", (int(attachment_id),)
        ).fetchone()
        return _row_to_attachment(row) if row else None
    finally:
        conn.close()


def list_task_attachments(task_id: int) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM task_attachments WHERE task_id = ? ORDER BY id ASC",
            (int(task_id),),
        ).fetchall()
        return [_row_to_attachment(r) for r in rows]
    finally:
        conn.close()


def attachment_file_path(att: dict[str, Any]) -> Path:
    return _attachment_dir(att["site_id"], att["id"]) / att["name"]


def save_upload(
    site_id: int, user_id: int | None, filename: str, data: bytes
) -> dict[str, Any]:
    info = inspect_upload(filename, data)
    conn = get_conn()
    try:
        with conn:
            if user_id is not None:
                pending = conn.execute(
                    "SELECT COUNT(*) FROM task_attachments WHERE user_id = ? AND task_id IS NULL",
                    (int(user_id),),
                ).fetchone()[0]
                if int(pending) >= MAX_PENDING_PER_USER:
                    raise AttachmentError(
                        "Слишком много неприкреплённых файлов. Отправьте или уберите лишние.",
                        429,
                    )
            att_id = conn.insert_returning_id(
                """
                INSERT INTO task_attachments (
                    site_id, task_id, user_id, original_name, kind, mime_type,
                    size_bytes, site_path, created_at
                ) VALUES (?, NULL, ?, ?, ?, ?, ?, '', ?)
                """,
                (
                    int(site_id),
                    user_id,
                    info["name"],
                    info["kind"],
                    info["mime"],
                    len(data),
                    now_str(),
                ),
            )
            site_path = ""
            if info["kind"] == "image":
                site_path = f"{ASSET_PREFIX}{att_id}-{info['name']}"
                conn.execute(
                    "UPDATE task_attachments SET site_path = ? WHERE id = ?",
                    (site_path, att_id),
                )
    finally:
        conn.close()
    folder = _attachment_dir(site_id, att_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / info["name"]).write_bytes(data)
    att = get_attachment(att_id)
    assert att is not None
    return att


def delete_pending_attachment(
    attachment_id: int, user_id: int | None
) -> dict[str, Any]:
    att = get_attachment(attachment_id)
    if not att or (att["user_id"] is not None and att["user_id"] != user_id):
        raise AttachmentError("Файл не найден.", 404)
    if att["task_id"] is not None:
        raise AttachmentError("Файл уже отправлен вместе с задачей.", 409)
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                "DELETE FROM task_attachments WHERE id = ? AND task_id IS NULL",
                (int(attachment_id),),
            )
    finally:
        conn.close()
    shutil.rmtree(_attachment_dir(att["site_id"], att["id"]), ignore_errors=True)
    return att


def _parse_ids(raw: Any) -> list[int]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise AttachmentError("Список вложений должен быть массивом.")
    ids: list[int] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, int) or item <= 0:
            raise AttachmentError("Некорректный номер вложения.")
        if item not in ids:
            ids.append(item)
    if len(ids) > MAX_FILES_PER_TASK:
        raise AttachmentError(
            f"К одному сообщению можно прикрепить не больше {MAX_FILES_PER_TASK} файлов."
        )
    return ids


def link_attachments_to_task(
    task_id: int, site_id: int, user_id: int | None, raw_ids: Any
) -> list[dict[str, Any]]:
    ids = _parse_ids(raw_ids)
    if not ids:
        return []
    conn = get_conn()
    try:
        with conn:
            for att_id in ids:
                row = conn.execute(
                    "SELECT * FROM task_attachments WHERE id = ?", (att_id,)
                ).fetchone()
                att = _row_to_attachment(row) if row else None
                if (
                    not att
                    or att["site_id"] != int(site_id)
                    or (att["user_id"] is not None and att["user_id"] != user_id)
                ):
                    raise AttachmentError("Прикреплённый файл не найден.", 404)
                if att["task_id"] is not None:
                    raise AttachmentError(
                        f"Файл «{att['name']}» уже отправлен с другой задачей.", 409
                    )
            for att_id in ids:
                conn.execute(
                    "UPDATE task_attachments SET task_id = ? WHERE id = ? AND task_id IS NULL",
                    (int(task_id), att_id),
                )
    finally:
        conn.close()
    return list_task_attachments(task_id)


def delete_task_attachments(task_ids: list[int]) -> None:
    if not task_ids:
        return
    conn = get_conn()
    try:
        rows = []
        for tid in task_ids:
            rows += conn.execute(
                "SELECT * FROM task_attachments WHERE task_id = ?", (int(tid),)
            ).fetchall()
        with conn:
            for tid in task_ids:
                conn.execute(
                    "DELETE FROM task_attachments WHERE task_id = ?", (int(tid),)
                )
    finally:
        conn.close()
    for row in rows:
        att = _row_to_attachment(row)
        shutil.rmtree(_attachment_dir(att["site_id"], att["id"]), ignore_errors=True)


def _shorten(text: str, limit: int) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n[... файл обрезан ...]"


def attachments_for_agent(task: dict[str, Any]) -> list[dict[str, Any]]:
    """Данные вложений для модели: текст файлов (обрезанный) и пути картинок."""
    # В ответе API у вложений нет site_id, поэтому для чтения файлов берём строки из БД.
    items = list_task_attachments(int(task["id"])) if task.get("id") else []
    result: list[dict[str, Any]] = []
    budget = TEXT_CHARS_TOTAL
    for att in items:
        if att.get("kind") == "image":
            result.append(
                {
                    "image": att["name"],
                    "path": att["site_path"],
                    "note": "вставить через <img src=...>",
                }
            )
            continue
        content = ""
        try:
            content = _decode_text(attachment_file_path(att).read_bytes())
        except (OSError, AttachmentError):
            content = ""
        limit = max(0, min(TEXT_CHARS_PER_FILE, budget))
        short = _shorten(content, limit) if limit else ""
        budget -= min(len(short), limit)
        result.append({"file": att["name"], "content": short})
    return result


def task_image_assets(task_id: int) -> list[tuple[str, Path]]:
    assets = []
    for att in list_task_attachments(task_id):
        if att["kind"] == "image" and att["site_path"]:
            src = attachment_file_path(att)
            if src.is_file():
                assets.append((att["site_path"], src))
    return assets


def copy_task_images_to_staging(task_id: int, attempt_num: int) -> None:
    staging = SITE_STAGING_DIR / f"task_{int(task_id)}" / f"attempt_{int(attempt_num)}"
    if not staging.is_dir():
        return
    for rel, src in task_image_assets(task_id):
        target = staging / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)


def _referenced_assets(task_id: int, contents: list[str]) -> list[tuple[str, Path]]:
    joined = "\n".join(contents)
    found = []
    for rel, src in task_image_assets(task_id):
        base = rel.rsplit("/", 1)[-1]
        if rel in joined or base in joined:
            found.append((rel, src))
    return found


def publish_task_images(
    task_id: int, site_slug: str, proposed: dict[str, str]
) -> list[str]:
    """Кладёт картинки задачи, на которые ссылается принятая правка, в папку uploads сайта."""
    ws = get_site_workspace_dir(site_slug)
    written = []
    for rel, src in _referenced_assets(task_id, list((proposed or {}).values())):
        target = ws / rel
        if not target.resolve().is_relative_to(ws.resolve()):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        written.append(rel)
    if written and (ws / ".git").exists():
        _git_commit(ws, written, f"[Task #{task_id}] Картинки из чата")
    return written


def _git_commit(ws: Path, paths: list[str], message: str) -> None:
    subprocess.run(
        ["git", "add", "--", *paths], cwd=ws, capture_output=True, check=False
    )
    subprocess.run(
        ["git", "commit", "-m", message], cwd=ws, capture_output=True, check=False
    )
