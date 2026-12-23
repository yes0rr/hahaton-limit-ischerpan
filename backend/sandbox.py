import difflib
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
ALLOWED_EXTS = {".html", ".css", ".js"}


class SandboxViolation(Exception):
    """Исключение при попытке агента выйти за рамки песочницы."""


def sanitize_slug(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9\-]+", "-", raw.lower()).strip("-")
    return slug[:32] or "site"


def get_site_workspace_dir(site_slug: str = PRIMARY_SITE_SLUG) -> Path:
    if site_slug == PRIMARY_SITE_SLUG:
        return SITE_WORKSPACE_DIR
    clean = sanitize_slug(site_slug)
    return SITE_PROJECTS_DIR / clean / "workspace"


def get_site_original_dir(site_slug: str = PRIMARY_SITE_SLUG) -> Path:
    if site_slug == PRIMARY_SITE_SLUG:
        return SITE_ORIGINAL_DIR
    clean = sanitize_slug(site_slug)
    return SITE_PROJECTS_DIR / clean / "original"


def get_site_allowed_files(site_slug: str = PRIMARY_SITE_SLUG) -> List[str]:
    if site_slug == PRIMARY_SITE_SLUG:
        return list(ALLOWED_FILES)
    ws = get_site_workspace_dir(site_slug)
    if not ws.exists():
        return ["index.html", "styles.css"]
    files = sorted(
        p.name for p in ws.iterdir() if p.is_file() and p.suffix.lower() in ALLOWED_EXTS
    )
    return files or ["index.html", "styles.css"]


def validate_filename(filename: str, site_slug: str = PRIMARY_SITE_SLUG) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise SandboxViolation("Пустое имя файла запрещено.")
    clean = filename.strip().replace("\\", "/")
    if clean.startswith("./"):
        clean = clean[2:]
    if "/" in clean or ".." in clean:
        raise SandboxViolation(
            f"Доступ запрещён: путь «{filename}» выходит за пределы папки сайта."
        )
    allowed = set(get_site_allowed_files(site_slug))
    if clean not in allowed:
        raise SandboxViolation(
            f"Файл «{clean}» не входит в разрешённый список файлов сайта ({', '.join(sorted(allowed))})."
        )
    return clean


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
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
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

    validated: Dict[str, str] = {}
    for raw_name, content in proposed_files.items():
        clean_name = validate_filename(raw_name, site_slug)
        if not isinstance(content, str) or not content.strip():
            raise SandboxViolation(
                f"Удаление или очистка файла «{clean_name}» запрещена правилами песочницы."
            )
        validated[clean_name] = content

    staging_path = SITE_STAGING_DIR / f"task_{task_id}" / f"attempt_{attempt_num}"
    if staging_path.exists():
        shutil.rmtree(staging_path)
    staging_path.mkdir(parents=True, exist_ok=True)

    base_files = read_workspace_files(site_slug=site_slug)
    for name, content in base_files.items():
        (staging_path / name).write_text(content, encoding="utf-8")

    changed_files: List[str] = []
    out_of_scope_files: List[str] = []
    diff_parts: List[str] = []
    diff_files: List[dict] = []
    declared_set = set(declared_task_files or [])

    for name, new_content in validated.items():
        old_content = base_files.get(name, "")
        (staging_path / name).write_text(new_content, encoding="utf-8")
        if old_content.replace("\r\n", "\n") != new_content.replace("\r\n", "\n"):
            changed_files.append(name)
            if declared_set and name not in declared_set:
                out_of_scope_files.append(name)
            d_text, d_lines, added, removed = build_structured_diff(old_content, new_content, name)
            diff_parts.append(d_text)
            diff_files.append(
                {
                    "filename": name,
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
