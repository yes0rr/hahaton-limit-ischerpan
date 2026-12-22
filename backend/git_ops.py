import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple

from .sandbox import (
    ALLOWED_FILES,
    PRIMARY_SITE_SLUG,
    SITE_ORIGINAL_DIR,
    SITE_PROJECTS_DIR,
    SITE_STAGING_DIR,
    SITE_WORKSPACE_DIR,
    get_site_original_dir,
    get_site_workspace_dir,
    validate_filename,
)


def _on_rm_error(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _run_git(args: List[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def ensure_workspace_initialized(site_slug: str = PRIMARY_SITE_SLUG) -> None:
    ws = get_site_workspace_dir(site_slug)
    orig = get_site_original_dir(site_slug)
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
        _run_git(["add", "."], ws)
        _run_git(["commit", "-m", f"Initial site ({site_slug})"], ws)


def create_starter_site_files(site_slug: str, name: str, domain: str) -> None:
    orig = get_site_original_dir(site_slug)
    ws = get_site_workspace_dir(site_slug)
    orig.mkdir(parents=True, exist_ok=True)
    ws.mkdir(parents=True, exist_ok=True)

    index_html = f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{name}</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <header>
    <div class="logo">{name}</div>
    <nav>
      <a href="#services">Услуги</a>
      <a href="#about">О проекте</a>
      <a href="#contacts">Контакты</a>
    </nav>
  </header>
  <main>
    <section class="hero">
      <h1>Добро пожаловать на сайт «{name}»</h1>
      <p>Подключённый проект ({domain}). Любые правки вносятся через песочницу под контролем человека.</p>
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
  <footer>© 2026 {name} · {domain}</footer>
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
        (folder / "index.html").write_text(index_html, encoding="utf-8")
        (folder / "styles.css").write_text(styles_css, encoding="utf-8")
    ensure_workspace_initialized(site_slug)


def commit_accepted_change(
    task_id: int,
    title: str,
    proposed_files: Dict[str, str],
    site_slug: str = PRIMARY_SITE_SLUG,
) -> Tuple[str, Dict[str, str]]:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    before_snapshot: Dict[str, str] = {}
    written: List[str] = []

    for raw_name, content in proposed_files.items():
        fname = validate_filename(raw_name, site_slug)
        fpath = ws / fname
        before_snapshot[fname] = fpath.read_text(encoding="utf-8") if fpath.exists() else ""
        fpath.write_text(content, encoding="utf-8")
        written.append(fname)

    _run_git(["add", *written], ws)
    msg = f"[Task #{task_id}] {title}".strip()
    res = _run_git(["commit", "-m", msg], ws)
    if res.returncode != 0 and "nothing to commit" not in (res.stdout + res.stderr).lower():
        raise RuntimeError(f"Ошибка git commit: {res.stderr or res.stdout}")

    rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
    commit_hash = rev.stdout.strip() or "HEAD"
    return commit_hash, before_snapshot


def rollback_task_change(
    task_id: int,
    title: str,
    commit_hash: str,
    before_snapshot: Dict[str, str],
    site_slug: str = PRIMARY_SITE_SLUG,
) -> str:
    ensure_workspace_initialized(site_slug)
    ws = get_site_workspace_dir(site_slug)
    if commit_hash:
        rev_res = _run_git(["revert", "--no-edit", commit_hash], ws)
        if rev_res.returncode == 0:
            rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
            return rev.stdout.strip()
        _run_git(["revert", "--abort"], ws)

    written: List[str] = []
    for raw_name, content in (before_snapshot or {}).items():
        fname = validate_filename(raw_name, site_slug)
        (ws / fname).write_text(content, encoding="utf-8")
        written.append(fname)
    if written:
        _run_git(["add", *written], ws)
        _run_git(["commit", "-m", f"[Rollback Task #{task_id}] {title}"], ws)
    rev = _run_git(["rev-parse", "--short", "HEAD"], ws)
    return rev.stdout.strip()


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


def get_git_log(site_slug: str = PRIMARY_SITE_SLUG, limit: int = 12) -> List[dict]:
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
