import difflib
import json
import re
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_ORIGINAL_DIR = ROOT_DIR / "site_original"
SITE_WORKSPACE_DIR = ROOT_DIR / "site_workspace"
SITE_STAGING_DIR = ROOT_DIR / "site_staging"
SITE_PROJECTS_DIR = ROOT_DIR / "site_projects"
DATA_DIR = ROOT_DIR / "data"

PRIMARY_SITE_SLUG = "open-city"

# Жёсткий белый список файлов учебного сайта «Открытый город» (песочница)
ALLOWED_FILES = [
    "index.html",
    "lesson.html",
    "signup.html",
    "about.html",
    "styles.css",
    "catalog.js",
]
ALLOWED_SET = set(ALLOWED_FILES)
ALLOWED_EXTS = {".html", ".htm", ".css", ".js"}
MAX_EDITABLE_FILE_BYTES = 512 * 1024
PREVIEW_ASSET_EXTS = {
    ".html", ".htm", ".css", ".js", ".mjs", ".json", ".webmanifest",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".map", ".txt", ".xml",
    ".mp4", ".webm", ".mp3", ".ogg", ".wav",
}
STAGING_COPY_EXTS = {
    ".mjs", ".json", ".webmanifest",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
}


class SandboxViolation(Exception):
    """Исключение при попытке агента выйти за рамки песочницы."""


def sanitize_slug(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9\-]+", "-", raw.lower()).strip("-")
    return slug[:32] or "site"


def get_site_workspace_dir(site_slug: str = PRIMARY_SITE_SLUG) -> Path:
    if site_slug == PRIMARY_SITE_SLUG:
        return SITE_WORKSPACE_DIR
    clean = sanitize_slug(site_slug)
    meta = SITE_PROJECTS_DIR / clean / "repository.json"
    if meta.is_file():
        try:
            path = json.loads(meta.read_text(encoding="utf-8")).get("site_path", "")
            repo = (SITE_PROJECTS_DIR / clean / "repository").resolve()
            candidate = (repo / path).resolve()
            if candidate.is_relative_to(repo):
                return candidate
        except (ValueError, OSError, TypeError):
            pass
    return SITE_PROJECTS_DIR / clean / "workspace"


def get_site_original_dir(site_slug: str = PRIMARY_SITE_SLUG) -> Path:
    if site_slug == PRIMARY_SITE_SLUG:
        return SITE_ORIGINAL_DIR
    clean = sanitize_slug(site_slug)
    return SITE_PROJECTS_DIR / clean / "original"


# Новые статические файлы, которые агент может создать внутри папки сайта.
NEW_FILE_EXTS = {".html", ".htm", ".css", ".js"}
_NEW_FILE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9А-Яа-яЁё][A-Za-z0-9А-Яа-яЁё._\- ]*$")
_RESERVED_NAMES = {"server.py", "db.py"}
_WINDOWS_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)


def is_safe_new_site_file(filename: str) -> bool:
    """Можно ли создать такой новый файл в папке сайта: относительный путь без .., без скрытых частей,
    только .html/.htm/.css/.js."""
    if not isinstance(filename, str) or not filename.strip():
        return False
    clean = filename.strip().replace("\\", "/")
    if clean.startswith("./"):
        clean = clean[2:]
    if not clean or clean.startswith("/") or len(clean) > 120:
        return False
    parts = clean.split("/")
    if len(parts) > 3:
        return False
    for part in parts:
        if (part.endswith((".", " ")) or not _NEW_FILE_SEGMENT_RE.fullmatch(part)
                or _WINDOWS_DEVICE.match(part)):
            return False
    if parts[-1].lower() in _RESERVED_NAMES:
        return False
    if any(part.lower() in {"node_modules", "backend", "__pycache__"} for part in parts[:-1]):
        return False
    return Path(parts[-1]).suffix.lower() in NEW_FILE_EXTS


def _extra_site_files(ws: Path) -> List[str]:
    files = []
    if not ws.exists():
        return files
    for path in ws.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(ws).as_posix()
        if rel in ALLOWED_SET or not is_safe_new_site_file(rel) or path.stat().st_size > MAX_EDITABLE_FILE_BYTES:
            continue
        files.append(rel)
    return sorted(files)


def get_site_allowed_files(site_slug: str = PRIMARY_SITE_SLUG) -> List[str]:
    if site_slug == PRIMARY_SITE_SLUG:
        return list(ALLOWED_FILES) + _extra_site_files(SITE_WORKSPACE_DIR)
    ws = get_site_workspace_dir(site_slug)
    if not ws.exists():
        return ["index.html", "styles.css"]
    files = []
    for path in ws.rglob("*"):
        if (not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ws.resolve())
                or any(part.startswith(".") or part == "node_modules" for part in path.relative_to(ws).parts)
                or path.suffix.lower() not in ALLOWED_EXTS or path.stat().st_size > MAX_EDITABLE_FILE_BYTES):
            continue
        try:
            path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            continue
        files.append(path.relative_to(ws).as_posix())
    files.sort(key=lambda p: (0 if p.lower() in {"index.html", "index.htm"} else (1 if p.lower().endswith((".html", ".htm")) else 2), p))
    return files or ["index.html", "styles.css"]


def validate_filename(filename: str, site_slug: str = PRIMARY_SITE_SLUG) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise SandboxViolation("Пустое имя файла запрещено.")
    clean = filename.strip().replace("\\", "/")
    if clean.startswith("./"):
        clean = clean[2:]
    parts = clean.split("/")
    if (clean.startswith("/") or any(part in ("", ".", "..") or part.startswith(".") or ":" in part for part in parts)):
        raise SandboxViolation(
            f"Доступ запрещён: путь «{filename}» выходит за пределы папки сайта."
        )
    allowed = set(get_site_allowed_files(site_slug))
    if clean not in allowed and not is_safe_new_site_file(clean):
        raise SandboxViolation(
            f"Файл «{clean}» не входит в разрешённый список файлов сайта ({', '.join(sorted(allowed))})."
        )
    root = get_site_workspace_dir(site_slug)
    if not (root / clean).resolve().is_relative_to(root.resolve()):
        raise SandboxViolation(f"Путь «{clean}» выходит за пределы папки сайта.")
    current = root
    for part in parts:
        if current.is_dir() and any(
            item.name != part and item.name.casefold() == part.casefold() for item in current.iterdir()
        ):
            raise SandboxViolation(f"Путь «{clean}» отличается от существующего только регистром.")
        current = current / part
        if current.is_symlink():
            raise SandboxViolation(f"Ссылка в пути «{clean}» недоступна для изменения.")
        if current.exists() and current != root / clean and not current.is_dir():
            raise SandboxViolation(f"Родительская папка для «{clean}» занята файлом.")
    if current.exists() and (clean not in allowed or not current.is_file()):
        raise SandboxViolation(f"Путь «{clean}» уже занят недоступным для правки файлом или папкой.")
    return clean


def safe_asset(root: Path, filename: str) -> Path:
    clean = str(filename or "").replace("\\", "/").strip("/")
    if not clean:
        clean = "index.html"
    parts = clean.split("/")
    if (any(part in ("", ".", "..") or part.startswith(".") or ":" in part for part in parts)):
        raise SandboxViolation("Недопустимый путь к файлу сайта.")
    path = root.joinpath(*parts)
    if path.is_dir():
        for candidate_name in ("index.html", "index.htm"):
            candidate = path / candidate_name
            if candidate.is_file():
                path = candidate
                break
    elif clean == "index.html" and not path.is_file() and (root / "index.htm").is_file():
        path = root / "index.htm"
    if (not path.resolve().is_relative_to(root.resolve()) or any(p.is_symlink() for p in [path, *path.parents] if p != root)
            or path.suffix.lower() not in PREVIEW_ASSET_EXTS
            or not path.is_file() or path.stat().st_size > 5 * 1024 * 1024):
        raise SandboxViolation("Файл сайта недоступен.")
    return path


def read_workspace_files(
    filenames: List[str] | None = None, site_slug: str = PRIMARY_SITE_SLUG
) -> Dict[str, str]:
    ws = get_site_workspace_dir(site_slug)
    allowed = get_site_allowed_files(site_slug)
    targets = allowed if filenames is None else [validate_filename(f, site_slug) for f in filenames]
    result: Dict[str, str] = {}
    for name in targets:
        path = ws / name
        if path.exists():
            result[name] = path.read_text(encoding="utf-8")
    return result


def build_structured_diff(old_text: str, new_text: str, filename: str) -> Tuple[str, List[dict], int, int]:
    old_lines = old_text.replace("\r\n", "\n").splitlines(keepends=True)
    new_lines = new_text.replace("\r\n", "\n").splitlines(keepends=True)
    unified = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"было/{filename}",
            tofile=f"стало/{filename}",
            n=3,
        )
    )
    diff_text = "".join(unified)
    parsed_lines: List[dict] = []
    added = 0
    removed = 0
    for line in unified:
        clean = line.rstrip("\r\n")
        if clean.startswith("+++") or clean.startswith("---"):
            kind = "meta"
        elif clean.startswith("@@"):
            kind = "hunk"
        elif clean.startswith("+"):
            kind = "add"
            added += 1
        elif clean.startswith("-"):
            kind = "del"
            removed += 1
        else:
            kind = "ctx"
        parsed_lines.append({"type": kind, "text": clean})
    return diff_text, parsed_lines, added, removed


def materialize_staging(
    task_id: int,
    attempt_num: int,
    proposed_files: Dict[str, str],
    declared_task_files: List[str],
    site_slug: str = PRIMARY_SITE_SLUG,
) -> dict:
    """
    Сохраняет предложенную правку агента в изолированную staging-папку,
    не изменяя рабочую копию сайта.
    """
    if not proposed_files:
        raise SandboxViolation("Агент не предложил ни одного файла для изменения.")

    base_files = read_workspace_files(site_slug=site_slug)
    declared_set = set(declared_task_files or [])
    validated: Dict[str, str] = {}
    seen = set()
    for raw_name, content in proposed_files.items():
        clean_name = validate_filename(raw_name, site_slug)
        if clean_name.casefold() in seen:
            raise SandboxViolation(f"Файл «{clean_name}» предложен несколько раз.")
        seen.add(clean_name.casefold())
        if clean_name not in base_files and clean_name not in declared_set:
            raise SandboxViolation(f"Новый файл «{clean_name}» не указан в подтверждённой карточке.")
        if not isinstance(content, str) or not content.strip():
            raise SandboxViolation(
                f"Удаление или очистка файла «{clean_name}» запрещена правилами песочницы."
            )
        validated[clean_name] = content

    staging_path = SITE_STAGING_DIR / f"task_{task_id}" / f"attempt_{attempt_num}"
    if staging_path.exists():
        shutil.rmtree(staging_path)
    staging_path.mkdir(parents=True, exist_ok=True)

    workspace = get_site_workspace_dir(site_slug)
    for path in workspace.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in STAGING_COPY_EXTS:
            continue
        name = path.relative_to(workspace).as_posix()
        try:
            source = safe_asset(workspace, name)
        except SandboxViolation:
            continue
        target = staging_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for name, content in base_files.items():
        target = staging_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")

    changed_files: List[str] = []
    out_of_scope_files: List[str] = []
    diff_parts: List[str] = []
    diff_files: List[dict] = []
    for name, new_content in validated.items():
        old_content = base_files.get(name, "")
        target = staging_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new_content.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
        if old_content.replace("\r\n", "\n") != new_content.replace("\r\n", "\n"):
            changed_files.append(name)
            if declared_set and name not in declared_set:
                out_of_scope_files.append(name)
            d_text, d_lines, added, removed = build_structured_diff(old_content, new_content, name)
            diff_parts.append(d_text)
            diff_files.append(
                {
                    "filename": name,
                    "created": name not in base_files,
                    "added": added,
                    "removed": removed,
                    "out_of_scope": bool(declared_set and name not in declared_set),
                    "lines": d_lines,
                }
            )

    return {
        "validated_files": validated,
        "changed_files": changed_files,
        "out_of_scope_files": out_of_scope_files,
        "diff_text": "\n".join(diff_parts),
        "diff_files": diff_files,
        "staging_url_prefix": f"/site/s/{site_slug}/staging/{task_id}/{attempt_num}",
    }


def cleanup_staging_attempt(task_id: int, attempt_num: int) -> None:
    """Удаляет staging-папку остановленной попытки, не трогая рабочую копию сайта."""
    staging_path = SITE_STAGING_DIR / f"task_{task_id}" / f"attempt_{attempt_num}"
    if staging_path.exists():
        shutil.rmtree(staging_path, ignore_errors=True)
