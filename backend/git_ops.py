import html
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .sandbox import (
    ALLOWED_FILES,
    PRIMARY_SITE_SLUG,
    SITE_ORIGINAL_DIR,
    SITE_PROJECTS_DIR,
    SITE_STAGING_DIR,
    SITE_WORKSPACE_DIR,
    PREVIEW_ASSET_EXTS,
    get_site_original_dir,
    get_site_workspace_dir,
    validate_filename,
)

# Строгие правила для имён веток и хэшей коммитов (защита от инъекции флагов git)
_BRANCH_RE = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,99}$")
_COMMIT_HASH_RE = re.compile(r"^[0-9a-fA-F]{4,40}$")
_DEFAULT_GIT_AUTHOR_NAME = "Notamedia AI"
_DEFAULT_GIT_AUTHOR_EMAIL = "agent@open-city.local"
_RESTORE_PREFIX_RE = re.compile(
    r"^(?:Восстановлена версия|Восстановление версии)\s+[0-9a-fA-F]{4,40}(?:\s*[:(]\s*(.*?)\s*\)?)?$",
    re.IGNORECASE,
)
_BRACKET_TAG_RE = re.compile(r"^\[(?:Task|Откат правки)\s*#\d+\]\s*", re.IGNORECASE)

# Таблица транслитерации кириллицы для читаемых имён веток
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "",
    "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


class GitOpError(RuntimeError):
    """Базовая ошибка git-операций с HTTP-статусом и понятным русским текстом."""
    def __init__(self, message: str, status: int = 400, conflicts: Optional[List[str]] = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.conflicts = conflicts or []


def transliterate_cyrillic(text: str) -> str:
    out = []
    for ch in str(text or ""):
        low = ch.lower()
        if low in _CYR_TO_LAT:
            out.append(_CYR_TO_LAT[low])
        else:
            out.append(ch)
    return "".join(out)


def build_git_author_args(
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
) -> List[str]:
    """Возвращает флаги git -c user.name=... -c user.email=... для коммита от имени пользователя или бота."""
    clean_name = re.sub(r"[\r\n\x00<>]+", " ", str(author_name or "")).strip()
    clean_name = re.sub(r"\s+", " ", clean_name)[:80]
    if not clean_name:
        return [
            "-c", f"user.name={_DEFAULT_GIT_AUTHOR_NAME}",
            "-c", f"user.email={_DEFAULT_GIT_AUTHOR_EMAIL}",
        ]
    clean_email = re.sub(r"[\r\n\x00<>\s]+", "", str(author_email or "")).strip()
    if "@" not in clean_email or len(clean_email) > 120:
        slug = re.sub(r"[^a-z0-9._-]+", "-", transliterate_cyrillic(clean_name).lower()).strip(".-_")
        clean_email = f"{(slug or 'user')[:48]}@users.site4sites.local"
    return ["-c", f"user.name={clean_name}", "-c", f"user.email={clean_email}"]


def _filter_branch_labels(refs: List[str]) -> List[str]:
    """Оставляет только понятные метки веток, скрывая служебные метки git (grafted, HEAD, origin/HEAD, теги)."""
    labels: List[str] = []
    seen = set()
    for raw in refs:
        r = str(raw or "").strip()
        if not r:
            continue
        low = r.lower()
        if low == "grafted" or r == "HEAD" or r.endswith("/HEAD") or r.startswith("tag: "):
            continue
        if r.startswith("HEAD -> "):
            r = r[len("HEAD -> "):].strip()
        if not r or r.lower() == "grafted" or r == "HEAD" or r.endswith("/HEAD"):
            continue
        if r not in seen:
            seen.add(r)
            labels.append(r)
    return labels


def _format_restore_commit_message(target_short: str, target_subj: str) -> str:
    """Формирует аккуратное сообщение коммита восстановления без вложенного дублирования."""
    label = re.sub(r"\s+", " ", str(target_subj or "")).strip()
    for _ in range(5):
        m = _RESTORE_PREFIX_RE.match(label)
        if not m:
            break
        inner = (m.group(1) or "").strip()
        if inner.endswith(")") and inner.count("(") < inner.count(")"):
            inner = inner[:-1].strip()
        label = inner
    stripped = _BRACKET_TAG_RE.sub("", label).strip()
    if stripped:
        label = stripped
    label = label.rstrip(" .…")
    if len(label) > 60:
        cut = label[:60].rsplit(" ", 1)[0].strip() or label[:60].strip()
        label = cut.rstrip(" .,;:-") + "…"
    return f"Восстановление версии {target_short}: {label}" if label else f"Восстановление версии {target_short}"


def validate_branch_name(branch_name: str) -> str:
    cleaned = str(branch_name or "").strip()
    if not cleaned:
        raise GitOpError("Укажите название ветки.", status=400)
    if (
        cleaned.startswith("-")
        or cleaned.startswith("/")
        or cleaned.endswith("/")
        or cleaned.endswith(".lock")
        or ".." in cleaned
        or "//" in cleaned
        or "@{" in cleaned
        or not _BRANCH_RE.match(cleaned)
    ):
        raise GitOpError(
            "Недопустимое название ветки. Используйте латинские буквы, цифры, дефис, подчёркивание или «/».",
            status=400,
        )
    return cleaned


def validate_commit_hash(commit_hash: str, allow_head: bool = False) -> str:
    cleaned = str(commit_hash or "").strip()
    if not cleaned:
        raise GitOpError("Укажите хэш версии (коммита).", status=400)
    if allow_head and cleaned == "HEAD":
        return "HEAD"
    if cleaned.startswith("-") or not _COMMIT_HASH_RE.match(cleaned):
        raise GitOpError("Некорректный хэш версии. Ожидается короткий или полный hex-хэш коммита.", status=400)
    return cleaned


def _on_rm_error(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _run_git(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
    try:
        env = None
        if any((parent / "repository.json").is_file() for parent in (cwd, *cwd.parents)
               if parent.parent == SITE_PROJECTS_DIR):
            env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
            env.update(
                GIT_CONFIG_NOSYSTEM="1",
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_TERMINAL_PROMPT="0",
                GIT_LFS_SKIP_SMUDGE="1",
                GIT_CONFIG_COUNT="1",
                GIT_CONFIG_KEY_0="core.quotepath",
                GIT_CONFIG_VALUE_0="false",
            )
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except FileNotFoundError:
        raise GitOpError(
            "Git не установлен на сервере. Операции с версиями временно недоступны.",
            status=503,
        )


def _branch_exists(ws: Path, branch_name: str) -> bool:
    res = _run_git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch_name}"], ws)
    return res.returncode == 0


def _commit_exists(ws: Path, commit_hash: str) -> bool:
    res = _run_git(["cat-file", "-e", f"{commit_hash}^{{commit}}"], ws)
    return res.returncode == 0


def _is_ancestor(ws: Path, ancestor: str, descendant: str = "HEAD") -> bool:
    res = _run_git(["merge-base", "--is-ancestor", ancestor, descendant], ws)
    return res.returncode == 0


def is_commit_ancestor(site_slug: str, ancestor_hash: str, target_ref: str = "HEAD") -> bool:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    clean_anc = validate_commit_hash(ancestor_hash)
    clean_tgt = validate_commit_hash(target_ref, allow_head=True)
    if not _commit_exists(ws, clean_anc):
        return False
    if clean_tgt != "HEAD" and not _commit_exists(ws, clean_tgt):
        return False
    return _is_ancestor(ws, clean_anc, clean_tgt)


def _ensure_clean_worktree(ws: Path) -> None:
    st = _run_git(["status", "--porcelain"], ws)
    if st.returncode == 0 and (st.stdout or "").strip():
        raise GitOpError(
            "В рабочей папке сайта есть несохранённые изменения. Сначала сохраните или отмените их.",
            status=409,
        )


def ensure_workspace_initialized(site_slug: str = PRIMARY_SITE_SLUG) -> None:
    ws = get_site_workspace_dir(site_slug)
    orig = get_site_original_dir(site_slug)
    if (SITE_PROJECTS_DIR / site_slug / "repository.json").is_file():
        return
    ws.mkdir(parents=True, exist_ok=True)

    if site_slug == PRIMARY_SITE_SLUG:
        for fname in ALLOWED_FILES:
            dst = ws / fname
            src = orig / fname
            if not dst.exists() and src.exists():
                shutil.copy2(src, dst)
    elif orig.exists():
        for src in orig.iterdir():
            if src.is_file() and not (ws / src.name).exists():
                shutil.copy2(src, ws / src.name)

    if not (ws / ".git").exists():
        _run_git(["init", "-b", "main"], ws)
        _run_git(["config", "user.name", "Notamedia AI Guard"], ws)
        _run_git(["config", "user.email", "agent@open-city.local"], ws)
        _run_git(["config", "core.autocrlf", "false"], ws)
        _run_git(["add", "--", "."], ws)
        _run_git(["commit", "-m", f"Исходная версия сайта ({site_slug})"], ws)


def create_starter_site_files(site_slug: str, name: str, domain: str) -> None:
    orig = get_site_original_dir(site_slug)
    ws = get_site_workspace_dir(site_slug)
    orig.mkdir(parents=True, exist_ok=True)
    ws.mkdir(parents=True, exist_ok=True)

    safe_name = html.escape(str(name or "").strip(), quote=True)
    safe_domain = html.escape(str(domain or "").strip(), quote=True)

    index_html = f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_name}</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <header>
    <div class="logo">{safe_name}</div>
    <nav>
      <a href="#services">Услуги</a>
      <a href="#about">О проекте</a>
      <a href="#contacts">Контакты</a>
    </nav>
  </header>
  <main>
    <section class="hero">
      <h1>Добро пожаловать на сайт «{safe_name}»</h1>
      <p>Подключённый проект ({safe_domain}). Любые правки вносятся через песочницу под контролем человека.</p>
      <a class="button" href="#contacts">Оставить заявку</a>
    </section>
    <section id="services" class="cards">
      <div class="card">
        <h2>Направление 1</h2>
        <p>Краткое описание основной услуги или продукта.</p>
      </div>
      <div class="card">
        <h2>Направление 2</h2>
        <p>Второй блок контента, который можно редактировать через агента.</p>
      </div>
    </section>
  </main>
  <footer>© 2026 {safe_name} · {safe_domain}</footer>
</body>
</html>
"""
    styles_css = """* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: Arial, sans-serif;
  background: #f8fafc;
  color: #0f172a;
  line-height: 1.5;
}
header, main, footer {
  max-width: 920px;
  margin: 0 auto;
  padding: 18px 24px;
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 1px solid #e2e8f0;
}
.logo { font-weight: bold; font-size: 18px; }
nav a { margin-left: 16px; color: #334155; text-decoration: none; }
.hero {
  background: #ffffff;
  border-radius: 14px;
  padding: 28px;
  margin-bottom: 20px;
  border: 1px solid #e2e8f0;
}
.button {
  display: inline-block;
  margin-top: 10px;
  background: #2563eb;
  color: #fff;
  padding: 10px 18px;
  border-radius: 8px;
  text-decoration: none;
  font-weight: bold;
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 16px;
}
.card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 18px;
}
footer { color: #64748b; font-size: 13px; }
"""
    for folder in (orig, ws):
        (folder / "index.html").write_text(index_html, encoding="utf-8", newline="\n")
        (folder / "styles.css").write_text(styles_css, encoding="utf-8", newline="\n")
    ensure_workspace_initialized(site_slug)


def _write_text_preserving_eol(fpath: Path, content: str) -> None:
    use_crlf = False
    if fpath.exists():
        try:
            use_crlf = b"\r\n" in fpath.read_bytes()
        except OSError:
            use_crlf = False
    normalized = content.replace("\r\n", "\n")
    fpath.write_text(normalized, encoding="utf-8", newline="\r\n" if use_crlf else "\n")


def commit_accepted_change(
    task_id: int,
    title: str,
    proposed_files: Dict[str, str],
    site_slug: str = PRIMARY_SITE_SLUG,
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
) -> Tuple[str, Dict[str, str]]:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    before_snapshot: Dict[str, str] = {}
    written: List[str] = []

    for raw_name, content in proposed_files.items():
        fname = validate_filename(raw_name, site_slug)
        fpath = ws / fname
        fpath.parent.mkdir(parents=True, exist_ok=True)
        before_snapshot[fname] = fpath.read_text(encoding="utf-8") if fpath.exists() else ""
        _write_text_preserving_eol(fpath, content)
        written.append(fname)

    _run_git(["add", "--", *written], ws)
    msg = f"[Task #{task_id}] {title}".strip()
    res = _run_git([*build_git_author_args(author_name, author_email), "commit", "-m", msg], ws)
    if res.returncode != 0 and "nothing to commit" not in (res.stdout + res.stderr).lower():
        raise GitOpError("Не удалось сохранить коммит в git.", status=500)

    rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
    commit_hash = rev.stdout.strip() or "HEAD"
    return commit_hash, before_snapshot


def rollback_task_change(
    task_id: int,
    title: str,
    commit_hash: str,
    before_snapshot: Dict[str, str],
    site_slug: str = PRIMARY_SITE_SLUG,
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
) -> str:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    _ensure_clean_worktree(ws)

    cur_branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], ws).stdout.strip() or "main"

    if commit_hash:
        clean_hash = validate_commit_hash(commit_hash)
        if not _commit_exists(ws, clean_hash):
            raise GitOpError(f"Коммит {clean_hash} не найден в истории версий.", status=404)
        if not _is_ancestor(ws, clean_hash, "HEAD"):
            raise GitOpError(
                f"Правка ({clean_hash}) не входит в текущую ветку «{cur_branch}». "
                "Переключитесь на ветку, где она была принята.",
                status=409,
            )

        rev_res = _run_git(["revert", "--no-commit", clean_hash], ws)
        if rev_res.returncode == 0:
            # Проверяем, есть ли реальные изменения для отката
            diff_cached = _run_git(["diff", "--cached", "--quiet"], ws)
            if diff_cached.returncode == 0:
                _run_git(["reset", "--merge", "HEAD"], ws)
                raise GitOpError(
                    "Изменения этой правки уже отсутствуют на сайте (вероятно, они были отменены ранее или при восстановлении версии).",
                    status=409,
                )
            msg = f"[Откат правки #{task_id}] {title}".strip()
            cm = _run_git([*build_git_author_args(author_name, author_email), "commit", "-m", msg], ws)
            if cm.returncode != 0:
                _run_git(["reset", "--merge", "HEAD"], ws)
                raise GitOpError("Не удалось зафиксировать коммит отката в git.", status=500)
            rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
            return rev.stdout.strip()

        # Откат конфликтует с более новыми правками: отменяем revert и НЕ затираем историю
        diff_u = _run_git(["diff", "--name-only", "--diff-filter=U"], ws)
        conflicts = [line.strip() for line in (diff_u.stdout or "").splitlines() if line.strip()]
        _run_git(["revert", "--abort"], ws)
        st_after = _run_git(["status", "--porcelain"], ws)
        if (st_after.stdout or "").strip():
            _run_git(["reset", "--hard", "HEAD"], ws)
        files_part = f" ({', '.join(conflicts)})" if conflicts else ""
        raise GitOpError(
            f"Нельзя безопасно откатить правку #{task_id}: поверх неё есть более новые изменения в тех же местах{files_part}. "
            "Откройте «Версии» и выберите нужную версию явно.",
            status=409,
            conflicts=conflicts,
        )

    # Фолбэк только если коммита вообще не было
    written: List[str] = []
    for raw_name, content in (before_snapshot or {}).items():
        fname = validate_filename(raw_name, site_slug)
        _write_text_preserving_eol(ws / fname, content)
        written.append(fname)
    if written:
        _run_git(["add", "--", *written], ws)
        _run_git([*build_git_author_args(author_name, author_email), "commit", "-m", f"[Откат правки #{task_id}] {title}".strip()], ws)
    rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
    return rev.stdout.strip()


def reset_demo_study_site_workspace(task_ids: Optional[List[int]] = None) -> None:
    """Сбрасывает файлы и git-историю только учебного сайта (open-city), не трогая site_projects."""
    for tid in task_ids or []:
        task_staging = SITE_STAGING_DIR / f"task_{int(tid)}"
        if task_staging.exists():
            shutil.rmtree(task_staging, onerror=_on_rm_error)
    if SITE_WORKSPACE_DIR.exists():
        shutil.rmtree(SITE_WORKSPACE_DIR, onerror=_on_rm_error)
    SITE_WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ALLOWED_FILES:
        src = SITE_ORIGINAL_DIR / fname
        if src.exists():
            shutil.copy2(src, SITE_WORKSPACE_DIR / fname)
    ensure_workspace_initialized(PRIMARY_SITE_SLUG)


def reset_demo_workspace() -> None:
    if SITE_STAGING_DIR.exists():
        shutil.rmtree(SITE_STAGING_DIR, onerror=_on_rm_error)
    if SITE_WORKSPACE_DIR.exists():
        shutil.rmtree(SITE_WORKSPACE_DIR, onerror=_on_rm_error)
    if SITE_PROJECTS_DIR.exists():
        shutil.rmtree(SITE_PROJECTS_DIR, onerror=_on_rm_error)
    SITE_WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ALLOWED_FILES:
        src = SITE_ORIGINAL_DIR / fname
        if src.exists():
            shutil.copy2(src, SITE_WORKSPACE_DIR / fname)
    ensure_workspace_initialized(PRIMARY_SITE_SLUG)


def get_git_log(site_slug: str = PRIMARY_SITE_SLUG, limit: int = 20) -> List[dict]:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    res = _run_git(["log", f"-n{limit}", "--pretty=format:%h|%ad|%s", "--date=format:%Y-%m-%d %H:%M:%S"], ws)
    if res.returncode != 0 or not res.stdout.strip():
        return []
    commits = []
    for line in res.stdout.strip().splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            commits.append({"hash": parts[0], "date": parts[1], "message": parts[2]})
    return commits


def get_default_branch(site_slug: str = PRIMARY_SITE_SLUG) -> str:
    meta = SITE_PROJECTS_DIR / site_slug / "repository.json"
    if meta.is_file():
        try:
            br = str(json.loads(meta.read_text(encoding="utf-8")).get("branch", "")).strip()
            if br:
                return br
        except (ValueError, OSError, TypeError):
            pass
    ws = get_site_workspace_dir(site_slug)
    if _branch_exists(ws, "main"):
        return "main"
    if _branch_exists(ws, "master"):
        return "master"
    cur = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], ws).stdout.strip()
    return cur if cur and cur != "HEAD" else "main"


def get_version_tree(site_slug: str = PRIMARY_SITE_SLUG, limit: int = 30) -> dict:
    """Возвращает реальное дерево версий (ветки, форки, коммиты и связи parent->child)."""
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    default_branch = get_default_branch(site_slug)

    cur_branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], ws).stdout.strip() or default_branch
    cur_head = _run_git(["rev-parse", "--short", "HEAD"], ws).stdout.strip()
    head_tree = _run_git(["rev-parse", "HEAD^{tree}"], ws).stdout.strip()

    on_branch_res = _run_git(["rev-list", f"-n{max(limit * 3, 60)}", "HEAD"], ws)
    on_branch_hashes = {line.strip() for line in (on_branch_res.stdout or "").splitlines() if line.strip()}

    br_res = _run_git(["branch", "--format=%(refname:short)|%(objectname:short)|%(HEAD)"], ws)
    branches = []
    for line in (br_res.stdout or "").splitlines():
        parts = line.split("|")
        if len(parts) == 3:
            branches.append(
                {
                    "name": parts[0],
                    "head": parts[1],
                    "is_current": parts[2].strip() == "*",
                    "is_main": parts[0] == default_branch,
                }
            )

    log_res = _run_git(
        [
            "log",
            "--all",
            "--date-order",
            f"-n{limit}",
            "--pretty=format:%H%x1f%h%x1f%T%x1f%P%x1f%ad%x1f%an%x1f%s%x1f%D",
            "--date=format:%Y-%m-%d %H:%M",
        ],
        ws,
    )
    commits = []
    for line in (log_res.stdout or "").splitlines():
        parts = line.split("\x1f", 7)
        if len(parts) < 7:
            continue
        full_h, short_h, tree_h, parents_str, dt, author, msg = parts[:7]
        refs_str = parts[7] if len(parts) > 7 else ""
        parents = [p[:7] for p in parents_str.split() if p]
        raw_refs = [r.strip() for r in refs_str.split(",") if r.strip()]
        refs = [r for r in raw_refs if r.lower() != "grafted" and not r.endswith("/HEAD")]
        branch_labels = _filter_branch_labels(raw_refs)
        commits.append(
            {
                "full_hash": full_h,
                "hash": short_h,
                "parents": parents,
                "date": dt,
                "author": author,
                "message": msg,
                "refs": refs,
                "branch_labels": branch_labels,
                "is_head": short_h == cur_head,
                "is_current_tree": bool(head_tree and tree_h == head_tree),
                "on_current_branch": full_h in on_branch_hashes,
                "is_merge": len(parents) > 1,
            }
        )

    commits.sort(key=lambda c: (0 if c["is_head"] else (1 if c["on_current_branch"] else 2)))

    return {
        "current_branch": cur_branch,
        "current_head": cur_head,
        "branches": branches,
        "commits": commits,
    }


def create_fork_branch(
    site_slug: str, fork_name: str, base_ref: str = "HEAD"
) -> Tuple[dict, str]:
    """Создаёт новую ветку-форк от основной версии или указанного коммита. Возвращает (tree, created_branch)."""
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    _ensure_clean_worktree(ws)

    raw_name = str(fork_name or "").strip()
    translit = transliterate_cyrillic(raw_name)
    safe = re.sub(r"[^a-zA-Z0-9_\-]+", "-", translit).strip("-_") or "experiment"
    safe = safe[:60]
    branch = safe if safe.startswith("fork/") else f"fork/{safe}"
    branch = validate_branch_name(branch)

    # Уникализируем, если ветка уже существует
    existing = {b["name"] for b in get_version_tree(site_slug)["branches"]}
    candidate = branch
    n = 2
    while candidate in existing:
        candidate = f"{branch}-{n}"
        n += 1

    ref = validate_commit_hash(base_ref or "HEAD", allow_head=True)
    if ref != "HEAD" and not _commit_exists(ws, ref):
        raise GitOpError(f"Базовая версия {ref} не найдена.", status=404)

    res = _run_git(["checkout", "-b", candidate, ref], ws)
    if res.returncode != 0:
        raise GitOpError("Не удалось создать ветку-форк. Проверьте базовую версию.", status=400)
    return get_version_tree(site_slug), candidate


def switch_branch(site_slug: str, branch_name: str) -> dict:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    clean_branch = validate_branch_name(branch_name)
    if not _branch_exists(ws, clean_branch):
        raise GitOpError(f"Ветка «{clean_branch}» не найдена.", status=404)
    _ensure_clean_worktree(ws)

    res = _run_git(["checkout", clean_branch], ws)
    if res.returncode != 0:
        raise GitOpError(f"Не удалось переключиться на ветку «{clean_branch}».", status=409)
    return get_version_tree(site_slug)


def merge_fork_to_main(
    site_slug: str,
    fork_branch: str,
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
) -> dict:
    """Вливает форк в основную ветку сайта. При конфликте отменяет merge и возвращает 409 со списком файлов."""
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    target_branch = get_default_branch(site_slug)
    clean_branch = validate_branch_name(fork_branch)
    if clean_branch == target_branch:
        return get_version_tree(site_slug)
    if not _branch_exists(ws, clean_branch):
        raise GitOpError(f"Ветка «{clean_branch}» не найдена.", status=404)
    _ensure_clean_worktree(ws)

    sw = _run_git(["checkout", target_branch], ws)
    if sw.returncode != 0:
        raise GitOpError(f"Не удалось переключиться на ветку «{target_branch}».", status=409)

    mg = _run_git([*build_git_author_args(author_name, author_email), "merge", "--no-ff", clean_branch, "-m", f"Слияние форка {clean_branch} в {target_branch}"], ws)
    if mg.returncode != 0:
        diff_u = _run_git(["diff", "--name-only", "--diff-filter=U"], ws)
        conflicts = [line.strip() for line in (diff_u.stdout or "").splitlines() if line.strip()]
        _run_git(["merge", "--abort"], ws)
        files_part = f": {', '.join(conflicts)}" if conflicts else ""
        raise GitOpError(
            f"Конфликт при слиянии ветки «{clean_branch}» в «{target_branch}»{files_part}. "
            f"Слияние отменено, чтобы не потерять правки в «{target_branch}».",
            status=409,
            conflicts=conflicts,
        )
    return get_version_tree(site_slug)


def restore_commit_version(
    site_slug: str,
    commit_hash: str,
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
) -> Tuple[dict, dict]:
    """Безопасно восстанавливает файлы сайта к состоянию любого коммита в дереве (новым коммитом).
    Возвращает (version_tree, meta). Если содержимое уже совпадает с HEAD, новый пустой коммит не создаётся."""
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    clean_hash = validate_commit_hash(commit_hash)
    if not _commit_exists(ws, clean_hash):
        raise GitOpError(f"Версия {clean_hash} не найдена в истории.", status=404)
    _ensure_clean_worktree(ws)

    cur_head = _run_git(["rev-parse", "--short", "HEAD"], ws).stdout.strip()
    target_short = _run_git(["rev-parse", "--short", clean_hash], ws).stdout.strip() or clean_hash
    target_subj = _run_git(["log", "-1", "--pretty=format:%s", clean_hash], ws).stdout.strip()
    target_tree = _run_git(["rev-parse", f"{clean_hash}^{{tree}}"], ws).stdout.strip()
    head_tree = _run_git(["rev-parse", "HEAD^{tree}"], ws).stdout.strip()

    if target_tree and head_tree and target_tree == head_tree:
        return get_version_tree(site_slug), {
            "already_current": True,
            "restored_to": target_short,
            "new_head": cur_head,
            "target_message": target_subj,
        }

    # read-tree --reset -u приводит индекс и рабочую папку в точное соответствие с clean_hash (включая удаление лишних файлов)
    rt = _run_git(["read-tree", "--reset", "-u", clean_hash], ws)
    if rt.returncode != 0:
        _run_git(["reset", "--hard", "HEAD"], ws)
        raise GitOpError(f"Не удалось восстановить версию {clean_hash}.", status=400)

    cm_msg = _format_restore_commit_message(target_short, target_subj)
    res = _run_git([*build_git_author_args(author_name, author_email), "commit", "-m", cm_msg], ws)
    if res.returncode != 0 and "nothing to commit" not in (res.stdout + res.stderr).lower():
        _run_git(["reset", "--hard", "HEAD"], ws)
        raise GitOpError("Не удалось зафиксировать восстановленную версию.", status=500)

    new_head = _run_git(["rev-parse", "--short", "HEAD"], ws).stdout.strip()
    return get_version_tree(site_slug), {
        "already_current": False,
        "restored_to": target_short,
        "new_head": new_head,
        "target_message": target_subj,
    }


def read_site_file_before_commit(
    site_slug: str,
    commit_hash: str,
    rel_path: str,
) -> Optional[bytes]:
    """
    Содержимое файла сайта в состоянии ДО принятия правки (родительский коммит
    коммита принятия). Возвращает None, если версии или файла нет.
    Используется предпросмотром «До» для уже принятых и откаченных правок.
    """
    commit = validate_commit_hash(commit_hash)
    clean = str(rel_path or "").replace("\\", "/").strip("/") or "index.html"
    parts = clean.split("/")
    if any(part in ("", ".", "..") or part.startswith(".") or ":" in part for part in parts):
        return None
    if Path(clean).suffix.lower() not in PREVIEW_ASSET_EXTS:
        return None
    ws = get_site_workspace_dir(site_slug)
    if not ws.is_dir() or not _commit_exists(ws, commit):
        return None
    parent_res = _run_git(["rev-parse", "--verify", "--quiet", f"{commit}^"], ws)
    parent = (parent_res.stdout or "").strip()
    if parent_res.returncode != 0 or not parent:
        return None
    try:
        res = subprocess.run(
            ["git", "show", f"{parent}:./{clean}"],
            cwd=str(ws),
            capture_output=True,
            timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    return res.stdout
