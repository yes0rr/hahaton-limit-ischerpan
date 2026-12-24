"""Import and publish Git-hosted static sites without storing repository credentials."""

import base64
import ipaddress
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .sandbox import SITE_PROJECTS_DIR

_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_PATH_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
_BRANCH = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}$")
_UNCOMPILED_SCRIPT_RE = re.compile(
    r'<script\b[^>]*\bsrc\s*=\s*["\'][^"\']*\.(?:tsx|jsx|ts|vue)(?:\?[^"\']*)?["\']',
    re.I,
)
_PREFERRED_STATIC_DIRS = (
    "dist", "build", "out", "public", "docs", "site", "web", "frontend", "www", "static",
)
_SKIP_SCAN_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next", ".nuxt", ".cache"}
_MAX_REPO_BYTES = 100 * 1024 * 1024
_MAX_DOWNLOAD_BYTES = 120 * 1024 * 1024
_MIN_FREE_DISK_BYTES = 250 * 1024 * 1024
_FORBIDDEN_HOST_SUFFIXES = (
    ".localhost", ".local", ".internal", ".invalid", ".lan", ".home",
    ".nip.io", ".sslip.io", ".xip.io", ".localtest.me", ".lvh.me", ".vcap.me",
)
_NETWORK_GIT_COMMANDS = {"clone", "fetch", "ls-remote", "push"}

_locks = {}
_locks_guard = threading.Lock()


class RepositoryError(RuntimeError):
    def __init__(self, message, status=400, *, code="", reason="", hint="", detected_paths=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.reason = reason or message
        self.hint = hint
        self.detected_paths = list(detected_paths or [])

    def to_dict(self):
        payload = {"error": str(self)}
        if self.code:
            payload["code"] = self.code
        if self.reason:
            payload["reason"] = self.reason
        if self.hint:
            payload["hint"] = self.hint
        if self.detected_paths:
            payload["detected_paths"] = self.detected_paths
        return payload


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


def _is_forbidden_host(host):
    low = (host or "").strip().lower().rstrip(".")
    if not low or low == "localhost" or low.endswith(_FORBIDDEN_HOST_SUFFIXES):
        return True
    try:
        ipaddress.ip_address(low.strip("[]"))
        return True
    except ValueError:
        pass
    return not _HOST_RE.fullmatch(low)


def _is_public_ip(addr):
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return (
        addr.is_global
        and not addr.is_private
        and not addr.is_loopback
        and not addr.is_link_local
        and not addr.is_multicast
        and not addr.is_reserved
        and not addr.is_unspecified
    )


def _assert_public_dns(url):
    host = (urlsplit(url).hostname or "").strip().lower().rstrip(".")
    if _is_forbidden_host(host):
        raise RepositoryError(
            "Недопустимый хост репозитория. Укажите публичный домен Git-хостинга.",
            400,
            code="forbidden_host",
            reason="Локальные адреса, IP-адреса и внутренние домены заблокированы из соображений безопасности.",
            hint="Используйте публичный домен Git-хостинга (github.com, gitverse.ru, gitlab.com и др.).",
        )
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as error:
        raise RepositoryError(
            "Не удалось определить IP-адрес хоста репозитория (DNS).",
            502,
            code="network_error",
            reason=f"Домен «{host}» не разрешается по DNS с сервера панели.",
            hint="Проверьте правильность домена в ссылке и доступность DNS на сервере.",
        ) from error
    resolved = []
    for family, _, _, _, sockaddr in infos:
        if family in (socket.AF_INET, socket.AF_INET6) and sockaddr:
            resolved.append(sockaddr[0])
    if not resolved:
        raise RepositoryError(
            "Не удалось определить IP-адрес хоста репозитория.",
            502,
            code="network_error",
            hint="Проверьте правильность домена в ссылке.",
        )
    for ip_str in resolved:
        try:
            addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
        except ValueError as error:
            raise RepositoryError(
                "Некорректный IP-адрес хоста репозитория.",
                400,
                code="forbidden_host",
            ) from error
        if not _is_public_ip(addr):
            raise RepositoryError(
                "Адрес репозитория ведёт на локальную или внутреннюю сеть и заблокирован.",
                400,
                code="forbidden_host",
                reason=f"Домен «{host}» разрешается во внутренний или непубличный IP-адрес.",
                hint="Подключайте только публичные Git-хостинги в интернете (например, github.com, gitverse.ru, gitlab.com).",
            )


def _dir_size_bytes(root):
    total = 0
    stack = [Path(root)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _check_free_disk_space(path):
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return
    if usage.free < _MIN_FREE_DISK_BYTES:
        raise RepositoryError(
            "На сервере недостаточно свободного места для загрузки репозитория.",
            507,
            code="insufficient_disk_space",
            reason="Свободное место на диске сервера ниже безопасного порога (250 МБ).",
            hint="Освободите место на диске сервера или удалите неиспользуемые сайты и повторите попытку.",
        )


def _clean_repo_segments(segments):
    if len(segments) < 2 or len(segments) > 6:
        raise RepositoryError(
            "Укажите полную HTTPS-ссылку на репозиторий (например: https://github.com/owner/repository).",
            code="invalid_url",
            hint="Ссылка должна содержать владельца и имя репозитория, например https://github.com/user/my-site.",
        )
    cleaned = []
    for index, seg in enumerate(segments):
        part = seg[:-4] if index == len(segments) - 1 and seg.lower().endswith(".git") else seg
        if not part or part in {".", ".."} or not _PATH_SEGMENT_RE.fullmatch(part):
            raise RepositoryError(
                "Некорректный адрес репозитория.",
                code="invalid_url",
                hint="Проверьте, что в ссылке нет лишних символов, параметров (?...) и фрагментов (#...).",
            )
        cleaned.append(part)
    return cleaned


def parse_repository_input(value, branch="", site_path=""):
    """Accepts canonical HTTPS repo URLs and browser /tree/<branch>/<dir> links."""
    raw = str(value or "").strip()
    if raw.startswith("git@") or raw.lower().startswith("ssh://"):
        raise RepositoryError(
            "SSH-ссылки (git@...) не поддерживаются для подключения.",
            code="ssh_not_supported",
            reason="Указана SSH-ссылка на репозиторий.",
            hint="Откройте репозиторий в браузере и скопируйте HTTPS-ссылку вида https://github.com/owner/repository.",
        )
    parsed = urlsplit(raw)
    if parsed.scheme.lower() != "https" or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment or parsed.port is not None:
        raise RepositoryError(
            "Укажите HTTPS-ссылку на публичный Git-репозиторий без токена, порта и параметров.",
            code="invalid_url",
            reason="Поддерживаются только чистые HTTPS-ссылки без логина, пароля, параметров (?...) и #якорей.",
            hint="Пример правильной ссылки: https://github.com/owner/repository (для приватного репо вставьте токен в отдельное поле ниже).",
        )
    host = (parsed.hostname or "").lower()
    if _is_forbidden_host(host):
        raise RepositoryError(
            "Недопустимый хост репозитория. Укажите публичный домен Git-хостинга.",
            code="forbidden_host",
            reason="Локальные адреса, IP-адреса и внутренние домены заблокированы из соображений безопасности.",
            hint="Используйте публичный домен, например github.com, gitverse.ru, gitlab.com, bitbucket.org или codeberg.org.",
        )

    segments = [part for part in parsed.path.strip("/").split("/") if part]
    detected_branch = str(branch or "").strip()
    detected_path = str(site_path or "").strip()

    # Поддержка браузерных ссылок вида /owner/repo/tree/<branch>[/<subdir>] или /-/tree/<branch>[/<subdir>]
    if len(segments) >= 4:
        marker_idx = None
        if segments[2] in {"tree", "blob", "content"}:
            marker_idx = 2
        elif len(segments) >= 5 and segments[2] == "-" and segments[3] in {"tree", "blob"}:
            marker_idx = 3
        if marker_idx is not None and len(segments) > marker_idx + 1:
            marker = segments[marker_idx]
            repo_segments = segments[:2]
            url_branch = segments[marker_idx + 1]
            tail = segments[marker_idx + 2:]
            if marker == "blob" and tail:
                tail = tail[:-1]
            if not detected_branch and url_branch:
                detected_branch = url_branch
            if not detected_path and tail:
                detected_path = "/".join(tail)
            segments = repo_segments

    cleaned = _clean_repo_segments(segments)
    canonical = f"https://{host}/{'/'.join(cleaned)}.git"
    return canonical, detected_branch, detected_path


def normalize_url(value):
    raw = str(value or "").strip()
    if raw.startswith("git@") or raw.lower().startswith("ssh://"):
        raise RepositoryError(
            "SSH-ссылки (git@...) не поддерживаются. Укажите HTTPS-ссылку на репозиторий.",
            code="ssh_not_supported",
            hint="Скопируйте HTTPS-ссылку вида https://github.com/owner/repository.",
        )
    parsed = urlsplit(raw)
    if (
        parsed.scheme.lower() != "https"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.port is not None
    ):
        raise RepositoryError(
            "Укажите HTTPS-ссылку на репозиторий GitHub, GitVerse, GitLab или другой публичный Git-хостинг без токена и параметров.",
            code="invalid_url",
            hint="Пример: https://github.com/owner/repository",
        )
    host = (parsed.hostname or "").lower()
    if _is_forbidden_host(host):
        raise RepositoryError(
            "Укажите публичный домен Git-хостинга (локальные адреса и IP запрещены).",
            code="forbidden_host",
            hint="Используйте публичный HTTPS-домен (github.com, gitverse.ru, gitlab.com и др.).",
        )
    segments = [part for part in parsed.path.strip("/").split("/") if part]
    cleaned = _clean_repo_segments(segments)
    return f"https://{host}/{'/'.join(cleaned)}.git"


def validate_branch(value):
    branch = str(value or "").strip()
    if (not branch or not _BRANCH.fullmatch(branch) or ".." in branch or "//" in branch
            or "@{" in branch or branch.endswith(("/", ".", ".lock")) or "/." in branch):
        raise RepositoryError(
            "Укажите корректное название ветки.",
            code="invalid_branch",
            hint="Используйте латинские буквы, цифры, дефис, точку или «/» (например: main, master, gh-pages), либо оставьте поле пустым.",
        )
    return branch


def validate_site_path(value):
    raw = str(value or "").strip().replace("\\", "/").strip("/")
    if raw in ("", "."):
        return ""
    parts = raw.split("/")
    if any(part in ("", ".", "..") or part.startswith(".") or ":" in part for part in parts):
        raise RepositoryError(
            "Путь к сайту должен находиться внутри репозитория.",
            code="invalid_site_path",
            hint="Укажите относительный путь к папке без «..» и скрытых директорий, например: docs или frontend/dist, либо оставьте пустым для корня.",
        )
    return "/".join(parts)


def _environment(url, token):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_LFS_SKIP_SMUDGE="1",
    )
    configs = [
        ("credential.helper", ""),
        ("http.followRedirects", "false"),
        ("protocol.file.allow", "never"),
        ("core.hooksPath", os.devnull),
        ("core.quotepath", "false"),
    ]
    # На Windows системный конфиг Git задаёт schannel; без него GIT_CONFIG_NOSYSTEM=1 ломает HTTPS SSL.
    if os.name == "nt":
        configs.append(("http.sslbackend", "schannel"))
    if token:
        if not isinstance(token, str) or len(token) > 1024 or any(ch in token for ch in "\r\n\x00"):
            raise RepositoryError(
                "Проверьте токен доступа.",
                code="invalid_token",
                hint="Токен не должен содержать переносы строк или пробелы по краям.",
            )
        host = (urlsplit(url).hostname or "").lower()
        if host == "gitverse.ru":
            username, password = token, ""
        elif "gitlab" in host:
            username, password = "oauth2", token
        else:
            username, password = "x-access-token", token
        encoded = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
        configs.append(("http.extraHeader", f"Authorization: Basic {encoded}"))
    env["GIT_CONFIG_COUNT"] = str(len(configs))
    for index, (key, value) in enumerate(configs):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def _safe_log_git_error(subcommand, stderr_text, token=""):
    cleaned = str(stderr_text or "").strip()
    if token:
        cleaned = cleaned.replace(token, "***")
    cleaned = re.sub(r"Basic\s+[A-Za-z0-9+/=]+", "Basic ***", cleaned, flags=re.I)
    first_lines = " | ".join(line.strip() for line in cleaned.splitlines()[:4] if line.strip())
    if first_lines:
        print(f"[repository.git] {subcommand} failed: {first_lines[:400]}", file=sys.stderr, flush=True)


def _classify_git_error(raw_output, *, token_used=False, requested_branch=""):
    failure = str(raw_output or "").lower()
    if "non-fast-forward" in failure or "fetch first" in failure:
        return RepositoryError(
            "Удалённая ветка изменилась во время отправки. Сначала обновите сайт из Git и повторите.",
            409,
            code="non_fast_forward",
            hint="Нажмите «Обновить из Git», чтобы подтянуть изменения команды, затем повторите выгрузку.",
        )
    if ("remote branch" in failure and "not found" in failure) or "couldn't find remote ref" in failure or "did not match any" in failure:
        br_label = f" «{requested_branch}»" if requested_branch else ""
        return RepositoryError(
            f"Ветка{br_label} не найдена в репозитории.",
            404,
            code="branch_not_found",
            reason=f"В удалённом репозитории нет ветки{br_label}.",
            hint="Оставьте поле «Ветка» пустым (подключится основная ветка автоматически) или проверьте точное имя ветки (например, main или master).",
        )
    if any(m in failure for m in ("appears to have cloned an empty repository", "does not have any commits yet", "not a valid object name head")):
        return RepositoryError(
            "Репозиторий пустой — в нём ещё нет ни одного коммита.",
            400,
            code="empty_repository",
            hint="Добавьте в репозиторий хотя бы index.html и сделайте первый коммит, затем повторите подключение.",
        )
    if any(m in failure for m in (
        "authentication failed",
        "http basic: access denied",
        "error: 403",
        "http 403",
        "returned error: 403",
        "returned error: 401",
        "could not read username",
        "terminal prompts disabled",
        "repository not found",
        "not found",
    )):
        if token_used:
            return RepositoryError(
                "Репозиторий отклонил доступ по указанному токену или не найден.",
                403,
                code="auth_failed",
                reason="Токен отклонён, истёк, не имеет нужных прав либо в адресе репозитория есть опечатка.",
                hint="Проверьте точность HTTPS-ссылки и права токена (для чтения — repo / Contents: Read; для выгрузки — Contents: Read & Write).",
            )
        return RepositoryError(
            "Репозиторий не найден или он закрытый (приватный).",
            403,
            code="repo_private_or_not_found",
            reason="По указанному адресу репозиторий недоступен без авторизации.",
            hint="Проверьте ссылку на опечатки. Если репозиторий приватный — вставьте Personal Access Token в поле «Токен», либо сделайте репозиторий публичным.",
        )
    if any(m in failure for m in ("ssl certificate", "certificate verify failed", "unable to get local issuer", "schannel", "tls", "gnutls")):
        return RepositoryError(
            "Ошибка проверки SSL-сертификата при подключении к Git-серверу.",
            502,
            code="ssl_error",
            reason="Git не смог проверить HTTPS-сертификат удалённого сервера.",
            hint="Проверьте системные CA-сертификаты и системное время на сервере; при работе через корпоративный прокси добавьте его корневой сертификат.",
        )
    if any(m in failure for m in ("redirect", "301", "302", "308")):
        return RepositoryError(
            "Сервер репозитория вернул перенаправление (redirect).",
            400,
            code="redirect_blocked",
            reason="Репозиторий перенаправляет на другой адрес (возможно, изменилось имя владельца или репозитория), а редиректы отключены для безопасности.",
            hint="Откройте репозиторий в браузере, скопируйте актуальную HTTPS-ссылку из адресной строки и вставьте её заново.",
        )
    if any(m in failure for m in (
        "could not resolve host",
        "failed to connect",
        "connection timed out",
        "operation timed out",
        "network is unreachable",
        "connection reset",
        "unable to access",
        "couldn't connect to server",
    )):
        return RepositoryError(
            "Сервер не смог подключиться к Git-хостингу по сети.",
            502,
            code="network_error",
            reason="Удалённый Git-хост недоступен с сервера панели (проблема DNS, сети, прокси или файрвола).",
            hint="Проверьте доступность хоста (например, github.com или gitverse.ru) с сервера и повторите попытку. При недоступности GitHub можно использовать зеркало на GitVerse.",
        )
    return RepositoryError(
        "Git не выполнил операцию.",
        502,
        code="git_failed",
        reason="Команда Git завершилась с ошибкой.",
        hint="Проверьте HTTPS-ссылку, имя ветки (лучше оставить пустым), права токена и сетевой доступ сервера к Git-хостингу.",
    )


def _extract_requested_branch(args):
    for idx, arg in enumerate(args):
        if arg == "--branch" and idx + 1 < len(args):
            return args[idx + 1]
        if isinstance(arg, str) and arg.startswith("refs/heads/"):
            return arg[len("refs/heads/"):]
        if isinstance(arg, str) and ":refs/heads/" in arg:
            return arg.split(":refs/heads/", 1)[1]
    return ""


def _run_git_monitored(args, cwd, env, timeout, monitor_dir, max_bytes):
    proc = subprocess.Popen(
        ["git", *args],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    out_chunks = []
    err_chunks = []

    def _drain(stream, bucket):
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                bucket.append(chunk)
        finally:
            try:
                stream.close()
            except OSError:
                pass

    t_out = threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True)
    t_err = threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True)
    t_out.start()
    t_err.start()

    deadline = time.monotonic() + timeout
    size_exceeded = False
    timed_out = False
    try:
        while proc.poll() is None:
            if monitor_dir is not None and max_bytes is not None and _dir_size_bytes(monitor_dir) > max_bytes:
                size_exceeded = True
                proc.kill()
                break
            if time.monotonic() > deadline:
                timed_out = True
                proc.kill()
                break
            time.sleep(0.2)
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        t_out.join(timeout=2)
        t_err.join(timeout=2)

    if size_exceeded:
        raise RepositoryError(
            "Размер репозитория превышает лимит 100 МБ — загрузка остановлена.",
            400,
            code="repo_too_large",
            reason="Объём загружаемых данных превысил допустимый лимит ещё во время скачивания.",
            hint="Удалите тяжёлые видео/архивы или папку node_modules из репозитория либо вынесите статический сайт в отдельный репозиторий до 100 МБ.",
        )
    if timed_out:
        raise subprocess.TimeoutExpired(["git", *args], timeout)

    stdout = b"".join(out_chunks).decode("utf-8", errors="replace")
    stderr = b"".join(err_chunks).decode("utf-8", errors="replace")
    return subprocess.CompletedProcess(["git", *args], proc.returncode, stdout, stderr)


def git(args, cwd, url, token="", timeout=90):
    subcmd = args[0] if args else ""
    requested_branch = _extract_requested_branch(args)
    if subcmd in _NETWORK_GIT_COMMANDS:
        _assert_public_dns(url)
    monitor_dir = None
    max_bytes = None
    if subcmd == "clone":
        _check_free_disk_space(cwd)
        monitor_dir = Path(cwd)
        max_bytes = _MAX_DOWNLOAD_BYTES
    elif subcmd == "fetch":
        _check_free_disk_space(cwd)
        monitor_dir = Path(cwd)
        max_bytes = _dir_size_bytes(cwd) + _MAX_DOWNLOAD_BYTES

    env = _environment(url, token)
    try:
        if monitor_dir is not None:
            result = _run_git_monitored(args, cwd, env, timeout, monitor_dir, max_bytes)
        else:
            result = subprocess.run(
                ["git", *args],
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
    except subprocess.TimeoutExpired as error:
        raise RepositoryError(
            "Превышено время ожидания ответа от Git-репозитория.",
            504,
            code="git_timeout",
            reason="Загрузка репозитория заняла слишком много времени (более 90 секунд).",
            hint="Проверьте размер репозитория (должен быть до 100 МБ без тяжёлых медиа/архивов) и скорость соединения с Git-хостингом.",
        ) from error
    except OSError as error:
        raise RepositoryError(
            "Git не установлен или недоступен на сервере.",
            503,
            code="git_unavailable",
            reason="Не удалось запустить системную утилиту git.",
            hint="Убедитесь, что Git установлен на сервере и доступен в переменной PATH.",
        ) from error
    if result.returncode:
        _safe_log_git_error(subcmd or "git", result.stderr or result.stdout, token=token)
        raise _classify_git_error(
            (result.stdout or "") + "\n" + (result.stderr or ""),
            token_used=bool(token),
            requested_branch=requested_branch,
        )
    return result.stdout.strip()


def _is_uncompiled_source_html(index_file, repo):
    try:
        content = index_file.read_text(encoding="utf-8", errors="ignore")[:32768]
    except OSError:
        return False
    if _UNCOMPILED_SCRIPT_RE.search(content):
        return True
    if "/@vite/client" in content or "%PUBLIC_URL%" in content:
        return True
    return False


def _detect_project_stack(repo):
    pkg = repo / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
        except ValueError:
            data = {}
        deps = {}
        for section in ("dependencies", "devDependencies"):
            if isinstance(data.get(section), dict):
                deps.update(data[section])
        if "next" in deps:
            return (
                "Next.js",
                "Соберите статический экспорт (`output: 'export'` и `npm run build`), закоммитьте папку `out` и укажите её в поле «Папка сайта».",
            )
        if "nuxt" in deps:
            return (
                "Nuxt",
                "Соберите статическую версию (`npx nuxi generate`), закоммитьте папку `.output/public` или `dist` и укажите её в поле «Папка сайта».",
            )
        if "vite" in deps:
            return (
                "Vite (React/Vue/TS)",
                "Выполните `npm run build`, добавьте собранную папку `dist` в репозиторий и укажите `dist` в поле «Папка сайта».",
            )
        if "react-scripts" in deps or "react" in deps:
            return (
                "React",
                "Выполните сборку (`npm run build`), добавьте папку `build` или `dist` в репозиторий и укажите её в поле «Папка сайта».",
            )
        if "@angular/core" in deps:
            return (
                "Angular",
                "Выполните `ng build`, добавьте собранную папку `dist/...` с файлом `index.html` в репозиторий и укажите её в поле «Папка сайта».",
            )
        if "astro" in deps or "svelte" in deps or "vue" in deps:
            return (
                "фронтенд-фреймворк со сборкой",
                "Соберите статические HTML/CSS/JS файлы (`npm run build`), закоммитьте папку `dist` и укажите её в поле «Папка сайта».",
            )
        return (
            "Node.js / npm",
            "Песочница открывает готовые статические сайты (HTML/CSS/JS с `index.html`) без серверной сборки. Соберите статическую версию и укажите папку с `index.html`.",
        )
    if (repo / "manage.py").is_file() or (repo / "requirements.txt").is_file() or (repo / "pyproject.toml").is_file():
        return (
            "Python-проект",
            "Серверный Python-код (Django/FastAPI/Flask) нельзя запустить напрямую в статической песочнице. Укажите подпапку со статическим `index.html` (например `frontend` или `docs`), если она есть.",
        )
    if (repo / "composer.json").is_file() or any(repo.glob("*.php")):
        return (
            "PHP-проект",
            "PHP-шаблоны требуют серверного интерпретатора и не поддерживаются напрямую. Подключите репозиторий с готовым статическим HTML/CSS/JS.",
        )
    return (
        "",
        "В корне или указанной папке должен лежать файл `index.html` со статическими HTML, CSS и JS файлами.",
    )


def _find_index_candidates(repo):
    """Returns (static_candidates, uncompiled_candidates) as relative POSIX dir paths."""
    static_candidates = []
    uncompiled_candidates = []
    repo_resolved = repo.resolve()
    for path in repo.rglob("*"):
        if not path.is_file() or path.name.lower() not in {"index.html", "index.htm"}:
            continue
        rel = path.relative_to(repo)
        if any(part in _SKIP_SCAN_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        if not path.resolve().is_relative_to(repo_resolved):
            continue
        folder = "" if len(rel.parts) == 1 else rel.parent.as_posix()
        if _is_uncompiled_source_html(path, repo):
            if folder not in uncompiled_candidates:
                uncompiled_candidates.append(folder)
        else:
            if folder not in static_candidates:
                static_candidates.append(folder)

    def rank(folder):
        if folder == "":
            return (0, 0, "")
        parts = folder.split("/")
        last = parts[-1].lower()
        pref = _PREFERRED_STATIC_DIRS.index(last) if last in _PREFERRED_STATIC_DIRS else len(_PREFERRED_STATIC_DIRS)
        return (1, pref, len(parts), folder)

    static_candidates.sort(key=rank)
    uncompiled_candidates.sort(key=rank)
    return static_candidates, uncompiled_candidates


def _resolve_site_root(repo, site_path):
    """Resolves static site root folder, auto-detecting common subdirectories when site_path is empty."""
    repo_resolved = repo.resolve()
    static_candidates, uncompiled_candidates = _find_index_candidates(repo)

    if site_path:
        root = (repo / site_path).resolve()
        if not root.is_relative_to(repo_resolved) or not root.is_dir():
            hint = (
                f"Найдены папки с index.html: {', '.join(p or '(корень)' for p in static_candidates[:5])}. Выберите одну из них."
                if static_candidates
                else "Оставьте поле «Папка сайта» пустым, чтобы система попробовала найти сайт автоматически."
            )
            raise RepositoryError(
                f"Папка «{site_path}» не найдена в выбранной ветке.",
                400,
                code="site_path_not_found",
                hint=hint,
                detected_paths=[p for p in static_candidates if p][:6],
            )
        idx = root / "index.html"
        if not idx.is_file():
            idx = root / "index.htm"
        if not idx.is_file():
            stack, stack_hint = _detect_project_stack(repo)
            if static_candidates:
                hint = (
                    f"В репозитории найдены другие папки с готовым index.html: "
                    f"{', '.join(p or '(корень)' for p in static_candidates[:5])}. Выберите нужную папку."
                )
            else:
                hint = stack_hint
            reason = (
                f"В папке «{site_path}» нет файла index.html"
                + (f" (обнаружен {stack})." if stack else ".")
            )
            raise RepositoryError(
                reason,
                400,
                code="missing_index_html",
                reason=reason,
                hint=hint,
                detected_paths=[p for p in static_candidates if p][:6],
            )
        if _is_uncompiled_source_html(idx, repo):
            stack, stack_hint = _detect_project_stack(repo)
            built = [p for p in static_candidates if p != site_path]
            hint = (
                f"В репозитории есть готовая статическая папка ({', '.join(built[:3])}) — выберите её, либо {stack_hint[0].lower() + stack_hint[1:]}"
                if built
                else stack_hint
            )
            raise RepositoryError(
                f"В папке «{site_path}» найден исходный {stack or 'проект со сборкой'}, который требует сборки.",
                400,
                code="build_required",
                reason="Файл index.html ссылается на несобранные исходники (.tsx/.jsx/.ts/.vue), которые браузер не может выполнить напрямую.",
                hint=hint,
                detected_paths=built[:6],
            )
        return root, site_path, False

    # site_path не указан: сначала проверяем корень
    if "" in static_candidates:
        return repo_resolved, "", False

    # Если в корне нет готового статического index.html, ищем подпапку автоматически
    if len(static_candidates) == 1:
        chosen = static_candidates[0]
        return (repo / chosen).resolve(), chosen, True

    if len(static_candidates) > 1:
        # Если есть ровно одна приоритетная папка сборки/статики верхнего уровня (например dist/docs/public/frontend), выбираем её
        top_preferred = [p for p in static_candidates if "/" not in p and p.lower() in _PREFERRED_STATIC_DIRS]
        if len(top_preferred) == 1:
            chosen = top_preferred[0]
            return (repo / chosen).resolve(), chosen, True
        raise RepositoryError(
            "В репозитории найдено несколько папок с сайтами — выберите нужную.",
            400,
            code="multiple_sites_found",
            reason=f"В корне нет index.html, но найдены папки: {', '.join(static_candidates[:6])}.",
            hint="Нажмите на нужную папку ниже или укажите её в поле «Папка сайта внутри репозитория».",
            detected_paths=static_candidates[:6],
        )

    # Готового статического index.html не нашли вообще — объясняем почему и как исправить
    stack, stack_hint = _detect_project_stack(repo)
    if uncompiled_candidates:
        reason = (
            f"Обнаружен исходный проект ({stack or 'TypeScript/JSX/Vue'}), который требует предварительной сборки."
        )
        raise RepositoryError(
            reason,
            400,
            code="build_required",
            reason=reason,
            hint=stack_hint,
        )
    reason = (
        f"В репозитории не найден файл index.html (обнаружен {stack})."
        if stack
        else "В репозитории не найден файл index.html."
    )
    raise RepositoryError(
        reason,
        400,
        code="missing_index_html",
        reason=reason,
        hint=stack_hint,
    )


def prepare_import(url, branch, site_path, token):
    url, branch, site_path = parse_repository_input(url, branch, site_path)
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
        try:
            git(["rev-parse", "--verify", "HEAD"], repo, url)
        except RepositoryError as error:
            raise RepositoryError(
                "Репозиторий пустой — в нём ещё нет ни одного коммита.",
                400,
                code="empty_repository",
                hint="Добавьте в репозиторий index.html и сделайте первый коммит, затем повторите подключение.",
            ) from error
        branch = validate_branch(git(["symbolic-ref", "--short", "HEAD"], repo, url))
        tree = git(["ls-tree", "-r", "HEAD"], repo, url)
        if any(line.startswith(("120000 ", "160000 ")) for line in tree.splitlines()):
            raise RepositoryError(
                "Репозитории с символическими ссылками или Git-подмодулями не поддерживаются.",
                400,
                code="symlinks_or_submodules",
                reason="В истории репозитория обнаружены символические ссылки (symlink) или подмодули (submodule).",
                hint="Удалите символические ссылки/подмодули из репозитория (они заблокированы политикой безопасности песочницы) и повторите подключение.",
            )
        git(["checkout", "--force", branch], repo, url)
        root, resolved_site_path, auto_detected = _resolve_site_root(repo, site_path)
        total = 0
        for path in repo.rglob("*"):
            if ".git" in path.relative_to(repo).parts:
                continue
            if path.is_symlink():
                raise RepositoryError(
                    "Символические ссылки в репозитории не поддерживаются.",
                    400,
                    code="symlinks_or_submodules",
                    hint="Удалите символические ссылки из репозитория и повторите подключение.",
                )
            if path.is_file():
                total += path.stat().st_size
                if total > _MAX_REPO_BYTES:
                    raise RepositoryError(
                        "Размер файлов репозитория превышает лимит 100 МБ.",
                        400,
                        code="repo_too_large",
                        reason="Общий размер файлов в репозитории превышает допустимые 100 МБ.",
                        hint="Удалите тяжёлые видео/архивы или папку node_modules из репозитория либо вынесите статический сайт в отдельный репозиторий до 100 МБ.",
                    )
        git(["config", "--local", "user.name", "Notamedia AI"], repo, url)
        git(["config", "--local", "user.email", "agent@notamedia.invalid"], repo, url)
        git(["config", "--local", "core.hooksPath", os.devnull], repo, url)
        git(["config", "--local", "core.quotepath", "false"], repo, url)
        head = git(["rev-parse", "HEAD"], repo, url)
        info = {
            "url": url,
            "branch": branch,
            "site_path": resolved_site_path,
            "base_commit": head,
            "auto_detected_path": auto_detected,
        }
        return temp, info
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


def replace_import(slug, temp, info, user_id):
    """Заменяет рабочую папку сайта новым импортом репозитория (перенастройка подключения)."""
    target = SITE_PROJECTS_DIR / slug
    existing = metadata(slug) if target.exists() else None
    if existing and existing.get("owner_user_id") is not None:
        info["owner_user_id"] = int(existing["owner_user_id"])
    else:
        info["owner_user_id"] = int(user_id)
    write_metadata(temp / "repository.json", info)
    backup = None
    if target.exists():
        backup = SITE_PROJECTS_DIR / (".import-reconnect-" + slug + "-" + str(int(time.time() * 1000)))
        target.rename(backup)
    try:
        temp.rename(target)
    except Exception:
        if backup is not None and backup.exists() and not target.exists():
            backup.rename(target)
        raise
    if backup is not None and backup.exists():
        remove_import(backup)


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
            raise RepositoryError(
                "В рабочей копии есть несохранённые изменения.",
                409,
                hint="Сначала примите или отмените текущие правки в песочнице.",
            )
        if git(["branch", "--show-current"], repo, url) != branch:
            raise RepositoryError(
                f"Сначала переключитесь на подключённую ветку «{branch}».",
                409,
                hint=f"Откройте окно «Версии» и переключитесь на ветку «{branch}».",
            )
        head = git(["rev-parse", "HEAD"], repo, url)
        remote = git(["ls-remote", "--heads", url, f"refs/heads/{branch}"], repo, url, token)
        remote_head = remote.split()[0] if remote else ""
        if not remote_head:
            raise RepositoryError(
                f"Подключённая ветка «{branch}» не найдена в репозитории.",
                409,
                code="branch_not_found",
                hint="Проверьте, не была ли ветка удалена или переименована в удалённом репозитории.",
            )
        if head == remote_head:
            info["base_commit"] = head
            write_metadata(metadata_path(slug), info)
            return {"commit": head, "already_current": True}
        if remote_head == info["base_commit"]:
            return {"commit": head, "already_current": True}
        if head != info["base_commit"]:
            raise RepositoryError(
                "Есть локальные неопубликованные правки. Согласуйте их с изменениями команды перед обновлением.",
                409,
                hint="Сначала выгрузите свои правки в Git или откатите локальные коммиты через «Версии».",
            )
        git(["fetch", "--no-tags", "--", url, f"refs/heads/{branch}"], repo, url, token)
        fetched = git(["rev-parse", "FETCH_HEAD"], repo, url)
        tree = git(["ls-tree", "-r", "-l", "FETCH_HEAD"], repo, url)
        total = 0
        for line in tree.splitlines():
            match = re.match(r"^(\d{6})\s+\w+\s+[0-9a-f]+\s+(\d+|-)\s", line)
            if not match or match[1] in {"120000", "160000"}:
                raise RepositoryError(
                    "В новой версии обнаружены символические ссылки или подмодули.",
                    400,
                    code="symlinks_or_submodules",
                    hint="Удалите символические ссылки и подмодули из новой версии репозитория.",
                )
            if match[2] != "-":
                total += int(match[2])
            if total > _MAX_REPO_BYTES:
                raise RepositoryError(
                    "Размер файлов новой версии превышает 100 МБ.",
                    400,
                    code="repo_too_large",
                    hint="Уменьшите размер файлов в репозитории до 100 МБ.",
                )
        prefix = validate_site_path(info.get("site_path", ""))
        index_path = (prefix + "/" if prefix else "") + "index.html"
        index_htm_path = (prefix + "/" if prefix else "") + "index.htm"
        try:
            try:
                git(["cat-file", "-e", f"FETCH_HEAD:{index_path}"], repo, url)
            except RepositoryError:
                git(["cat-file", "-e", f"FETCH_HEAD:{index_htm_path}"], repo, url)
            git(["merge-base", "--is-ancestor", head, fetched], repo, url)
        except RepositoryError as error:
            raise RepositoryError(
                "Новая версия несовместима с рабочей копией или в ней нет index.html.",
                409,
                hint="Проверьте, что в удалённой ветке сохранился index.html и история не была перезаписана через force-push.",
            ) from error
        if git(["rev-parse", "HEAD"], repo, url) != head:
            raise RepositoryError("Локальная версия изменилась во время обновления. Повторите операцию.", 409)
        git(["merge", "--ff-only", "FETCH_HEAD"], repo, url)
        info["base_commit"] = fetched
        write_metadata(metadata_path(slug), info)
        return {"commit": fetched, "already_current": False}
    finally:
        lock.release()


def publish(slug, token, publish_current_branch=False):
    info = metadata(slug)
    if not info:
        raise RepositoryError("У сайта не подключён репозиторий.", 404)
    if not token:
        raise RepositoryError(
            "Для отправки изменений укажите токен с правом записи.",
            400,
            code="token_required",
            hint="Создайте Personal Access Token с правом записи в репозиторий (Contents: Read & Write / repo) и вставьте его в поле ниже.",
        )
    with _locks_guard:
        lock = _locks.setdefault(slug, threading.Lock())
    if not lock.acquire(blocking=False):
        raise RepositoryError("Отправка этого сайта уже выполняется.", 409)
    try:
        repo = SITE_PROJECTS_DIR / slug / "repository"
        url, branch = normalize_url(info["url"]), validate_branch(info["branch"])
        if git(["status", "--porcelain", "--untracked-files=normal"], repo, url):
            raise RepositoryError(
                "В рабочей копии есть несохранённые изменения. Сначала сохраните или отмените их.",
                409,
            )
        current = git(["branch", "--show-current"], repo, url)
        if current != branch:
            if not publish_current_branch or not current:
                raise RepositoryError(
                    f"Сначала переключитесь на подключённую ветку «{branch}».",
                    409,
                    hint=f"Откройте «Версии», влейте форк или переключитесь на ветку «{branch}», либо отметьте отправку текущей ветки-форка.",
                )
            target_branch = validate_branch(current)
            head = git(["rev-parse", "HEAD"], repo, url)
            remote = git(["ls-remote", "--heads", url, f"refs/heads/{target_branch}"], repo, url, token)
            remote_head = remote.split()[0] if remote else ""
            if remote_head == head:
                return {"commit": head, "branch": target_branch, "already_published": True, "is_fork": True}
            if git(["rev-parse", "HEAD"], repo, url) != head:
                raise RepositoryError("Локальная версия изменилась во время отправки. Повторите операцию.", 409)
            git(["push", "--", url, f"{head}:refs/heads/{target_branch}"], repo, url, token)
            return {"commit": head, "branch": target_branch, "already_published": False, "is_fork": True}

        head = git(["rev-parse", "HEAD"], repo, url)
        base = info["base_commit"]
        remote = git(["ls-remote", "--heads", url, f"refs/heads/{branch}"], repo, url, token)
        remote_head = remote.split()[0] if remote else ""
        if remote_head != base:
            if remote_head == head:
                info["base_commit"] = head
                write_metadata(metadata_path(slug), info)
                return {"commit": head, "branch": branch, "already_published": True}
            raise RepositoryError(
                "Ветка в репозитории изменилась после подключения или прошлой выгрузки. Сначала согласуйте изменения команды.",
                409,
                hint="Нажмите «Обновить из Git», чтобы загрузить актуальную версию ветки.",
            )
        try:
            git(["merge-base", "--is-ancestor", base, head], repo, url)
        except RepositoryError as error:
            raise RepositoryError(
                "Локальная история разошлась с подключённой веткой. Проверьте версии перед отправкой.",
                409,
            ) from error
        if git(["rev-parse", "HEAD"], repo, url) != head:
            raise RepositoryError("Локальная версия изменилась во время отправки. Повторите операцию.", 409)
        git(["push", "--", url, f"{head}:refs/heads/{branch}"], repo, url, token)
        info["base_commit"] = head
        write_metadata(metadata_path(slug), info)
        return {"commit": head, "branch": branch, "already_published": head == base}
    finally:
        lock.release()
