"""Import and publish Git-hosted sites without storing repository credentials."""

import base64
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from .sandbox import SITE_PROJECTS_DIR

_REPOSITORY_URL = re.compile(r"^https://(github\.com|gitverse\.ru)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$", re.I)
_BRANCH = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}$")
_locks = {}
_locks_guard = threading.Lock()


class RepositoryError(RuntimeError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def remove_import(path):
    root = SITE_PROJECTS_DIR.resolve()
    target = Path(path).resolve()
    if target.parent != root or not target.name.startswith(".import-"):
        raise RepositoryError("Некорректная временная папка импорта.", 500)
    if target.exists():
        def unlock_and_retry(function, name, _):
            os.chmod(name, stat.S_IWRITE)
            function(name)
        shutil.rmtree(target, onerror=unlock_and_retry)


def write_metadata(path, info):
    fd, filename = tempfile.mkstemp(prefix=".repository-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(info, file, ensure_ascii=False)
        os.replace(filename, path)
    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def normalize_url(value):
    match = _REPOSITORY_URL.fullmatch(str(value or "").strip())
    if not match or match[2] in {".", ".."} or match[3] in {".", ".."}:
        raise RepositoryError("Укажите HTTPS-ссылку на репозиторий GitHub или GitVerse без токена и дополнительных параметров.")
    return f"https://{match[1].lower()}/{match[2]}/{match[3]}.git"


def validate_branch(value):
    branch = str(value or "").strip()
    if (not branch or not _BRANCH.fullmatch(branch) or ".." in branch or "//" in branch
            or "@{" in branch or branch.endswith(("/", ".", ".lock")) or "/." in branch):
        raise RepositoryError("Укажите корректное название ветки.")
    return branch


def validate_site_path(value):
    raw = str(value or "").strip().replace("\\", "/").strip("/")
    if raw in ("", "."):
        return ""
    parts = raw.split("/")
    if any(part in ("", ".", "..") or part.startswith(".") or ":" in part for part in parts):
        raise RepositoryError("Путь к сайту должен находиться внутри репозитория.")
    return "/".join(parts)


def _environment(url, token):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1")
    configs = [("credential.helper", ""), ("http.followRedirects", "false"),
               ("protocol.file.allow", "never"), ("core.hooksPath", os.devnull)]
    if token:
        if not isinstance(token, str) or len(token) > 1024 or any(ch in token for ch in "\r\n\x00"):
            raise RepositoryError("Проверьте токен доступа.")
        is_gitverse = urlsplit(url).hostname == "gitverse.ru"
        username = token if is_gitverse else "x-access-token"
        password = "" if is_gitverse else token
        encoded = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
        configs.append(("http.extraHeader", f"Authorization: Basic {encoded}"))
    env["GIT_CONFIG_COUNT"] = str(len(configs))
    for index, (key, value) in enumerate(configs):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def git(args, cwd, url, token="", timeout=90):
    try:
        result = subprocess.run(["git", *args], cwd=str(cwd), env=_environment(url, token),
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RepositoryError("Git недоступен или соединение с репозиторием прервалось.", 502) from error
    if result.returncode:
        # Git output may contain credentials, repository contents or host details.
        failure = (result.stdout + result.stderr).lower()
        if "non-fast-forward" in failure or "fetch first" in failure:
            raise RepositoryError("Удалённая ветка изменилась во время отправки. Согласуйте изменения и повторите.", 409)
        if any(value in failure for value in ("authentication failed", "http basic: access denied", "error: 403", "http 403")):
            raise RepositoryError("Репозиторий отклонил доступ. Проверьте права токена и выбранную ветку.", 403)
        raise RepositoryError("Git не выполнил операцию. Проверьте адрес, ветку, права токена и соединение.", 502)
    return result.stdout.strip()


def prepare_import(url, branch, site_path, token):
    url = normalize_url(url)
    site_path = validate_site_path(site_path)
    if branch:
        branch = validate_branch(branch)
    SITE_PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".import-", dir=SITE_PROJECTS_DIR))
    try:
        repo = temp / "repository"
        args = ["clone", "--no-checkout", "--single-branch", "--depth", "1"]
        if branch:
            args.extend(["--branch", branch])
        git(args + ["--", url, str(repo)], temp, url, token)
        branch = validate_branch(git(["symbolic-ref", "--short", "HEAD"], repo, url))
        tree = git(["ls-tree", "-r", "HEAD"], repo, url)
        if any(line.startswith(("120000 ", "160000 ")) for line in tree.splitlines()):
            raise RepositoryError("Репозитории с символическими ссылками или подмодулями пока не поддерживаются.")
        git(["checkout", "--force", branch], repo, url)
        root = (repo / site_path).resolve()
        if not root.is_relative_to(repo.resolve()) or not root.is_dir():
            raise RepositoryError("Папка сайта не найдена в выбранной ветке.")
        if not (root / "index.html").is_file():
            raise RepositoryError("В выбранной папке нет index.html. Укажите папку готового статического сайта.")
        total = 0
        for path in repo.rglob("*"):
            if ".git" in path.relative_to(repo).parts:
                continue
            if path.is_symlink():
                raise RepositoryError("Символические ссылки в репозитории не поддерживаются.")
            if path.is_file():
                total += path.stat().st_size
                if total > 100 * 1024 * 1024:
                    raise RepositoryError("Размер файлов репозитория превышает 100 МБ.")
        git(["config", "--local", "user.name", "Notamedia AI"], repo, url)
        git(["config", "--local", "user.email", "agent@notamedia.invalid"], repo, url)
        git(["config", "--local", "core.hooksPath", os.devnull], repo, url)
        head = git(["rev-parse", "HEAD"], repo, url)
        return temp, {"url": url, "branch": branch, "site_path": site_path, "base_commit": head}
    except Exception:
        remove_import(temp)
        raise


def metadata_path(slug):
    return SITE_PROJECTS_DIR / slug / "repository.json"


def metadata(slug):
    path = metadata_path(slug)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def install_import(slug, temp, info, user_id):
    target = SITE_PROJECTS_DIR / slug
    if target.exists():
        raise RepositoryError("Рабочая папка сайта уже существует.", 409)
    info["owner_user_id"] = int(user_id)
    write_metadata(temp / "repository.json", info)
    temp.rename(target)


def sync(slug, token):
    info = metadata(slug)
    if not info:
        raise RepositoryError("У сайта не подключён репозиторий.", 404)
    with _locks_guard:
        lock = _locks.setdefault(slug, threading.Lock())
    if not lock.acquire(blocking=False):
        raise RepositoryError("Операция с этим репозиторием уже выполняется.", 409)
    try:
        repo = SITE_PROJECTS_DIR / slug / "repository"
        url, branch = normalize_url(info["url"]), validate_branch(info["branch"])
        if git(["status", "--porcelain", "--untracked-files=normal"], repo, url):
            raise RepositoryError("В рабочей копии есть несохранённые изменения.", 409)
        if git(["branch", "--show-current"], repo, url) != branch:
            raise RepositoryError(f"Сначала переключитесь на подключённую ветку «{branch}».", 409)
        head = git(["rev-parse", "HEAD"], repo, url)
        remote = git(["ls-remote", "--heads", url, f"refs/heads/{branch}"], repo, url, token)
        remote_head = remote.split()[0] if remote else ""
        if not remote_head:
            raise RepositoryError("Подключённая ветка не найдена в репозитории.", 409)
        if head == remote_head:
            info["base_commit"] = head
            write_metadata(metadata_path(slug), info)
            return {"commit": head, "already_current": True}
        if remote_head == info["base_commit"]:
            return {"commit": head, "already_current": True}
        if head != info["base_commit"]:
            raise RepositoryError("Есть локальные неопубликованные правки. Согласуйте их с изменениями команды перед обновлением.", 409)
        git(["fetch", "--no-tags", "--", url, f"refs/heads/{branch}"], repo, url, token)
        fetched = git(["rev-parse", "FETCH_HEAD"], repo, url)
        tree = git(["ls-tree", "-r", "-l", "FETCH_HEAD"], repo, url)
        total = 0
        for line in tree.splitlines():
            match = re.match(r"^(\d{6})\s+\w+\s+[0-9a-f]+\s+(\d+|-)\s", line)
            if not match or match[1] in {"120000", "160000"}:
                raise RepositoryError("В новой версии обнаружены символические ссылки или подмодули.")
            if match[2] != "-":
                total += int(match[2])
            if total > 100 * 1024 * 1024:
                raise RepositoryError("Размер файлов новой версии превышает 100 МБ.")
        prefix = validate_site_path(info.get("site_path", ""))
        index_path = (prefix + "/" if prefix else "") + "index.html"
        try:
            git(["cat-file", "-e", f"FETCH_HEAD:{index_path}"], repo, url)
            git(["merge-base", "--is-ancestor", head, fetched], repo, url)
        except RepositoryError as error:
            raise RepositoryError("Новая версия несовместима с рабочей копией или в ней нет index.html.", 409) from error
        if git(["rev-parse", "HEAD"], repo, url) != head:
            raise RepositoryError("Локальная версия изменилась во время обновления. Повторите операцию.", 409)
        git(["merge", "--ff-only", "FETCH_HEAD"], repo, url)
        info["base_commit"] = fetched
        write_metadata(metadata_path(slug), info)
        return {"commit": fetched, "already_current": False}
    finally:
        lock.release()


def publish(slug, token):
    info = metadata(slug)
    if not info:
        raise RepositoryError("У сайта не подключён репозиторий.", 404)
    if not token:
        raise RepositoryError("Для отправки изменений укажите токен с правом записи.")
    with _locks_guard:
        lock = _locks.setdefault(slug, threading.Lock())
    if not lock.acquire(blocking=False):
        raise RepositoryError("Отправка этого сайта уже выполняется.", 409)
    try:
        repo = SITE_PROJECTS_DIR / slug / "repository"
        url, branch = normalize_url(info["url"]), validate_branch(info["branch"])
        if git(["status", "--porcelain", "--untracked-files=normal"], repo, url):
            raise RepositoryError("В рабочей копии есть несохранённые изменения. Сначала сохраните или отмените их.", 409)
        current = git(["branch", "--show-current"], repo, url)
        if current != branch:
            raise RepositoryError(f"Сначала переключитесь на подключённую ветку «{branch}».", 409)
        head = git(["rev-parse", "HEAD"], repo, url)
        base = info["base_commit"]
        remote = git(["ls-remote", "--heads", url, f"refs/heads/{branch}"], repo, url, token)
        remote_head = remote.split()[0] if remote else ""
        if remote_head != base:
            if remote_head == head:
                info["base_commit"] = head
                write_metadata(metadata_path(slug), info)
                return {"commit": head, "already_published": True}
            raise RepositoryError("Ветка в репозитории изменилась после подключения или прошлой выгрузки. Сначала согласуйте изменения команды.", 409)
        try:
            git(["merge-base", "--is-ancestor", base, head], repo, url)
        except RepositoryError as error:
            raise RepositoryError("Локальная история разошлась с подключённой веткой. Проверьте версии перед отправкой.", 409) from error
        if git(["rev-parse", "HEAD"], repo, url) != head:
            raise RepositoryError("Локальная версия изменилась во время отправки. Повторите операцию.", 409)
        git(["push", "--", url, f"{head}:refs/heads/{branch}"], repo, url, token)
        info["base_commit"] = head
        write_metadata(metadata_path(slug), info)
        return {"commit": head, "already_published": head == base}
    finally:
        lock.release()
