import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie

SESSION_COOKIE_NAME = "nm_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 дней

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 32 * 1024 * 1024

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

_RATE_LIMIT_MAX_FAILS = 10
_RATE_LIMIT_IP_MAX_FAILS = 30
_REGISTER_LIMIT_MAX = 10
_PW_CHANGE_LIMIT_MAX = 10
_PW_CHANGE_IP_LIMIT_MAX = 30
_RATE_LIMIT_WINDOW_SEC = 10 * 60  # 10 минут
_RATE_LIMIT_SWEEP_INTERVAL_SEC = 5 * 60  # чистим устаревшие ключи раз в 5 минут
_rate_lock = threading.Lock()
_last_rate_sweep = 0.0
_failed_logins_pair: dict[tuple[str, str], list[float]] = {}
_failed_logins_email: dict[str, list[float]] = {}
_failed_logins_ip: dict[str, list[float]] = {}
_register_attempts_ip: dict[str, list[float]] = {}
_failed_pw_change_user: dict[int, list[float]] = {}
_failed_pw_change_ip: dict[str, list[float]] = {}


def normalize_email(email: str) -> str:
    return str(email or "").strip().lower()


def validate_email(email: str) -> tuple[bool, str]:
    norm = normalize_email(email)
    if not norm or len(norm) > 254 or not _EMAIL_RE.match(norm):
        return False, "Введите корректный адрес электронной почты."
    return True, norm


def validate_name(name: str) -> tuple[bool, str]:
    cleaned = str(name or "").strip()
    if not cleaned:
        return False, "Укажите имя."
    if len(cleaned) > 80:
        return False, "Имя не должно превышать 80 символов."
    return True, cleaned


def validate_password(password: str) -> tuple[bool, str]:
    raw = str(password or "")
    if len(raw) < 8:
        return False, "Пароль должен содержать не менее 8 символов."
    if len(raw) > 128:
        return False, "Пароль не должен превышать 128 символов."
    return True, raw


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${dk_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = base64.b64decode(parts[4].encode("ascii"))
        expected = base64.b64decode(parts[5].encode("ascii"))
        dk = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
            maxmem=max(_SCRYPT_MAXMEM, 128 * r * n * 2),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, expected)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_session_token(raw)


def parse_session_cookie(cookie_header: str) -> str:
    if not cookie_header:
        return ""
    jar = SimpleCookie()
    try:
        jar.load(cookie_header)
    except (CookieError, ValueError, TypeError):
        return ""
    morsel = jar.get(SESSION_COOKIE_NAME)
    if not morsel:
        return ""
    return morsel.value.strip()


def build_session_cookie(
    raw_token: str, secure: bool = False, max_age: int = SESSION_TTL_SECONDS
) -> str:
    parts = [
        f"{SESSION_COOKIE_NAME}={raw_token}",
        "HttpOnly",
        "SameSite=Lax",
        "Path=/",
        f"Max-Age={max_age}",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def build_clear_session_cookie(secure: bool = False) -> str:
    return build_session_cookie("", secure=secure, max_age=0)


def _prune(bucket: dict, key, cutoff: float) -> list[float]:
    timestamps = [t for t in bucket.get(key, []) if t > cutoff]
    if timestamps:
        bucket[key] = timestamps
    else:
        bucket.pop(key, None)
    return timestamps


def _sweep_stale_buckets(now: float, cutoff: float, force: bool = False) -> None:
    """Удаляет устаревшие записи из всех словарей лимитов (вызывать под _rate_lock)."""
    global _last_rate_sweep
    if not force and (now - _last_rate_sweep) < _RATE_LIMIT_SWEEP_INTERVAL_SEC:
        return
    _last_rate_sweep = now
    for bucket in (
        _failed_logins_pair,
        _failed_logins_email,
        _failed_logins_ip,
        _register_attempts_ip,
        _failed_pw_change_user,
        _failed_pw_change_ip,
    ):
        for k in list(bucket.keys()):
            _prune(bucket, k, cutoff)


def check_login_rate_limit(client_ip: str, email_lower: str) -> bool:
    """Возвращает True, если попытка входа разрешена, иначе False (лимит исчерпан)."""
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    email_key = email_lower or ""
    pair_key = (ip_key, email_key)
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        if len(_prune(_failed_logins_pair, pair_key, cutoff)) >= _RATE_LIMIT_MAX_FAILS:
            return False
        if (
            email_key
            and len(_prune(_failed_logins_email, email_key, cutoff))
            >= _RATE_LIMIT_MAX_FAILS
        ):
            return False
        return (
            not len(_prune(_failed_logins_ip, ip_key, cutoff))
            >= _RATE_LIMIT_IP_MAX_FAILS
        )


def record_login_failure(client_ip: str, email_lower: str) -> None:
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    email_key = email_lower or ""
    pair_key = (ip_key, email_key)
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        p = _prune(_failed_logins_pair, pair_key, cutoff)
        p.append(now)
        _failed_logins_pair[pair_key] = p
        if email_key:
            e = _prune(_failed_logins_email, email_key, cutoff)
            e.append(now)
            _failed_logins_email[email_key] = e
        i = _prune(_failed_logins_ip, ip_key, cutoff)
        i.append(now)
        _failed_logins_ip[ip_key] = i


def clear_login_failures(client_ip: str, email_lower: str) -> None:
    ip_key = client_ip or "unknown"
    email_key = email_lower or ""
    pair_key = (ip_key, email_key)
    with _rate_lock:
        _failed_logins_pair.pop(pair_key, None)
        if email_key:
            _failed_logins_email.pop(email_key, None)


def check_register_rate_limit(client_ip: str) -> bool:
    """Возвращает True, если попытка регистрации с этого IP разрешена."""
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        return len(_prune(_register_attempts_ip, ip_key, cutoff)) < _REGISTER_LIMIT_MAX


def record_register_attempt(client_ip: str) -> None:
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        attempts = _prune(_register_attempts_ip, ip_key, cutoff)
        attempts.append(now)
        _register_attempts_ip[ip_key] = attempts


def check_password_change_rate_limit(client_ip: str, user_id: int) -> bool:
    """Возвращает True, если попытка смены пароля разрешена."""
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        if len(_prune(_failed_pw_change_user, user_id, cutoff)) >= _PW_CHANGE_LIMIT_MAX:
            return False
        return (
            not len(_prune(_failed_pw_change_ip, ip_key, cutoff))
            >= _PW_CHANGE_IP_LIMIT_MAX
        )


def record_password_change_failure(client_ip: str, user_id: int) -> None:
    now = time.monotonic()
    cutoff = now - _RATE_LIMIT_WINDOW_SEC
    ip_key = client_ip or "unknown"
    with _rate_lock:
        _sweep_stale_buckets(now, cutoff)
        u = _prune(_failed_pw_change_user, user_id, cutoff)
        u.append(now)
        _failed_pw_change_user[user_id] = u
        i = _prune(_failed_pw_change_ip, ip_key, cutoff)
        i.append(now)
        _failed_pw_change_ip[ip_key] = i


def clear_password_change_failures(user_id: int) -> None:
    with _rate_lock:
        _failed_pw_change_user.pop(user_id, None)
