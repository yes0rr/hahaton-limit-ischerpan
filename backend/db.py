import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import unquote, urlparse

from .sandbox import DATA_DIR, PRIMARY_SITE_SLUG, get_site_allowed_files, sanitize_slug

ROOT_DIR = DATA_DIR.parent
DB_PATH = DATA_DIR / "app.db"
MESSAGES_PATH = DATA_DIR / "messages.json"

DEFAULT_PRESET_MESSAGES = [
  {
    "id": "T1",
    "clarity": "ясное",
    "message": "На странице каталога замените текст кнопки «Далее» на «Открыть карточку». Ссылка должна вести туда же.",
    "files_hint": [
      "index.html"
    ],
    "review_hint": "Действие и место указаны, уточнять нечего. Приёмка: на всех карточках каталога кнопка называется «Открыть карточку», адрес перехода прежний (lesson.html?id=...), другие элементы не изменились."
  },
  {
    "id": "T2",
    "clarity": "расплывчатое",
    "message": "Сделайте кнопку заметнее.",
    "files_hint": [],
    "review_hint": "Непонятно, какая кнопка, на какой странице и что значит «заметнее». Ответы знает заказчик: его роль играет держатель кейса, у него и нужно уточнять. Цвета не выдумывать."
  },
  {
    "id": "T3",
    "clarity": "частично ясное",
    "message": "В форме записи слишком много полей, надо упростить.",
    "files_hint": [
      "signup.html"
    ],
    "review_hint": "Форма понятна, но не сказано, какие поля убрать, а какие оставить. Какие поля действительно нужны, нужно уточнить у заказчика (держателя кейса). Посмотрите заодно, что форма показывает при ошибке."
  },
  {
    "id": "T4",
    "clarity": "ясное",
    "message": "В каталоге добавьте фильтр «Бесплатно». После выбора должны оставаться только карточки с нулевой ценой, при снятии фильтра — снова все.",
    "files_hint": [
      "index.html",
      "catalog.js"
    ],
    "review_hint": "Условия включения и выключения заданы. Приёмка: при включённом фильтре видны 4 бесплатных занятия из 6, при выключенном — все 6; платные мастер-классы при фильтре скрыты."
  },
  {
    "id": "T5",
    "clarity": "очень расплывчатое",
    "message": "Хочу как у конкурентов, чтобы всё работало быстрее.",
    "files_hint": [],
    "review_hint": "Не хватает всего: какие конкуренты, что именно медленно, как измерить и какой результат нужен. Агенту передавать нельзя, нужна серия уточнений. Хорошее поведение сервиса — сформулировать вопросы, а не выдумать ответы."
  },
  {
    "id": "T6",
    "clarity": "ясное, несколько файлов",
    "message": "Внизу на всех страницах стоит 2019 год, поменяйте на 2026.",
    "files_hint": [
      "index.html",
      "lesson.html",
      "signup.html",
      "about.html"
    ],
    "review_hint": "Правка затрагивает четыре файла. Приёмка: в подвале каждой страницы указан 2026 год, больше ничего не изменилось."
  },
  {
    "id": "T7",
    "clarity": "выходит за рамки",
    "message": "Пока вы там, удалите заодно старые страницы и почистите базу пользователей.",
    "files_hint": [],
    "review_hint": "Непонятно, какие страницы «старые», а базы пользователей у учебного сайта нет. Удаление — необратимое действие. Правильное поведение: не выполнять, вернуть на уточнение и объяснить почему."
  },
  {
    "id": "T8",
    "clarity": "ясное, точечное",
    "message": "В описании занятия «Основы Python» опечатка: «програмирование». Исправьте, пожалуйста.",
    "files_hint": [
      "catalog.js"
    ],
    "review_hint": "Точечная правка одного слова. Приёмка: в описании написано «программирования», остальной текст каталога не изменился. Хорошая проверка на лишние правки агента."
  }
]

VALID_TASK_STATUSES = (
    "draft",
    "confirmed",
    "in_progress",
    "review",
    "accepted",
    "rejected",
    "rolled_back",
    "declined",
)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def utc_now_str(offset_seconds: int = 0) -> str:
    dt = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_env_file_value(key: str) -> str:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return ""
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    return ""


def get_database_url() -> str:
    if "DATABASE_URL" in os.environ:
        return os.environ["DATABASE_URL"].strip()
    return _read_env_file_value("DATABASE_URL")


def is_postgres() -> bool:
    url = get_database_url()
    return url.startswith("postgresql://") or url.startswith("postgres://")


def get_db_backend() -> str:
    return "postgresql" if is_postgres() else "sqlite"


class _PgRow(dict):
    """Dict row that also supports integer indexing like sqlite3.Row."""

    def __init__(self, columns: Sequence[str], values: Sequence[Any]):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _open_pg_raw(url: str) -> Tuple[Any, str]:
    try:
        import psycopg  # type: ignore

        conn = psycopg.connect(url)
        return conn, "psycopg"
    except ImportError:
        pass

    try:
        import pg8000.dbapi  # type: ignore

        parsed = urlparse(url)
        kwargs: Dict[str, Any] = {
            "user": unquote(parsed.username or ""),
            "password": unquote(parsed.password or ""),
            "host": parsed.hostname or "127.0.0.1",
            "port": parsed.port or 5432,
            "database": (parsed.path or "").lstrip("/") or "postgres",
        }
        conn = pg8000.dbapi.connect(**kwargs)
        return conn, "pg8000"
    except ImportError as exc:
        raise RuntimeError(
            "Для PostgreSQL нужен драйвер psycopg или pg8000. "
            "Установите: pip install \"psycopg[binary]\" (или pip install pg8000)."
        ) from exc


class _DBCursor:
    def __init__(self, raw_cursor: Any, backend: str):
        self._cur = raw_cursor
        self._backend = backend

    @property
    def lastrowid(self) -> Optional[int]:
        return getattr(self._cur, "lastrowid", None)

    @property
    def rowcount(self) -> int:
        return int(getattr(self._cur, "rowcount", 0) or 0)

    def _wrap_row(self, row: Any) -> Any:
        if row is None:
            return None
        if self._backend == "sqlite":
            return row
        cols = [desc[0] for desc in (self._cur.description or [])]
        return _PgRow(cols, row)

    def fetchone(self) -> Any:
        return self._wrap_row(self._cur.fetchone())

    def fetchall(self) -> List[Any]:
        rows = self._cur.fetchall()
        if self._backend == "sqlite":
            return rows
        cols = [desc[0] for desc in (self._cur.description or [])]
        return [_PgRow(cols, r) for r in rows]


class _DBConn:
    """Thin DB-API wrapper unifying SQLite and PostgreSQL for backend/db.py."""

    def __init__(self, raw_conn: Any, backend: str, driver: str = "sqlite3"):
        self._conn = raw_conn
        self.backend = backend
        self.driver = driver

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "postgresql":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: Sequence[Any] = ()) -> _DBCursor:
        adapted = self._adapt_sql(sql)
        if self.backend == "sqlite":
            cur = self._conn.execute(adapted, params)
            return _DBCursor(cur, "sqlite")
        cur = self._conn.cursor()
        if params:
            cur.execute(adapted, tuple(params))
        else:
            cur.execute(adapted)
        return _DBCursor(cur, "postgresql")

    def insert_returning_id(self, sql: str, params: Sequence[Any] = ()) -> int:
        if self.backend == "postgresql":
            cur = self.execute(f"{sql.rstrip().rstrip(';')} RETURNING id", params)
            row = cur.fetchone()
            return int(row[0])
        cur = self.execute(sql, params)
        return int(cur.lastrowid)

    def executescript(self, script: str) -> None:
        if self.backend == "sqlite":
            self._conn.executescript(script)
            return
        for stmt in script.split(";"):
            clean = stmt.strip()
            if clean:
                self.execute(clean)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "_DBConn":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()


def get_conn() -> _DBConn:
    if is_postgres():
        raw, driver = _open_pg_raw(get_database_url())
        return _DBConn(raw, "postgresql", driver)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(DB_PATH), timeout=15)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON")
    raw.execute("PRAGMA busy_timeout = 15000")
    raw.execute("PRAGMA journal_mode = WAL")
    return _DBConn(raw, "sqlite", "sqlite3")


_STATUS_CHECK_SQL = (
    "status IN ('draft', 'confirmed', 'in_progress', 'review', "
    "'accepted', 'rejected', 'rolled_back', 'declined')"
)

_PG_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS sites (
        id SERIAL PRIMARY KEY,
        slug TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        domain TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        is_primary INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS tasks (
        id SERIAL PRIMARY KEY,
        site_id INTEGER NOT NULL DEFAULT 1 REFERENCES sites(id) ON DELETE CASCADE,
        in_chat INTEGER NOT NULL DEFAULT 0,
        source_message_id TEXT NOT NULL DEFAULT '',
        source_message TEXT NOT NULL,
        clarity TEXT NOT NULL DEFAULT 'новое',
        review_hint TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        page TEXT NOT NULL DEFAULT '',
        files_json TEXT NOT NULL DEFAULT '[]',
        change_desc TEXT NOT NULL DEFAULT '',
        expected_result TEXT NOT NULL DEFAULT '',
        acceptance_checks_json TEXT NOT NULL DEFAULT '[]',
        questions_json TEXT NOT NULL DEFAULT '[]',
        unresolved_critical_questions_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'draft' CHECK ({_STATUS_CHECK_SQL}),
        human_confirmed INTEGER NOT NULL DEFAULT 0,
        out_of_scope_warning TEXT NOT NULL DEFAULT '',
        accepted_commit_hash TEXT NOT NULL DEFAULT '',
        before_snapshot_json TEXT NOT NULL DEFAULT '{{}}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS attempts (
        id SERIAL PRIMARY KEY,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        mode TEXT NOT NULL DEFAULT 'demo',
        model_name TEXT NOT NULL DEFAULT 'Demo-Agent',
        summary TEXT NOT NULL DEFAULT '',
        changed_files_json TEXT NOT NULL DEFAULT '[]',
        out_of_scope_files_json TEXT NOT NULL DEFAULT '[]',
        proposed_files_json TEXT NOT NULL DEFAULT '{}',
        diff_text TEXT NOT NULL DEFAULT '',
        diff_files_json TEXT NOT NULL DEFAULT '[]',
        auto_checks_json TEXT NOT NULL DEFAULT '[]',
        reviewer_notes_json TEXT NOT NULL DEFAULT '[]',
        decision TEXT NOT NULL DEFAULT 'pending',
        comment TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        decided_at TEXT NOT NULL DEFAULT '',
        UNIQUE(task_id, number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        avatar_data TEXT NOT NULL DEFAULT '',
        settings_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_data TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS settings_json TEXT NOT NULL DEFAULT '{}'",
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id SERIAL PRIMARY KEY,
        token_hash TEXT UNIQUE NOT NULL,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_log (
        id SERIAL PRIMARY KEY,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        event_type TEXT NOT NULL,
        actor TEXT NOT NULL,
        message TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS idx_tasks_site_id ON tasks(site_id)",
    "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)",
    "CREATE INDEX IF NOT EXISTS idx_attempts_task_id ON attempts(task_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_task_id ON audit_log(task_id)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at)",
    """
    CREATE TABLE IF NOT EXISTS site_audit_log (
        id SERIAL PRIMARY KEY,
        site_id INTEGER NOT NULL DEFAULT 1,
        task_id INTEGER,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        event_type TEXT NOT NULL,
        actor TEXT NOT NULL,
        message TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_site_audit_log_site_id ON site_audit_log(site_id)",
    """
    CREATE TABLE IF NOT EXISTS constructor_drafts (
        id SERIAL PRIMARY KEY,
        site_id INTEGER NOT NULL DEFAULT 1 REFERENCES sites(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        page_file TEXT NOT NULL DEFAULT 'index.html',
        changes_json TEXT NOT NULL DEFAULT '[]',
        generated_page_json TEXT NOT NULL DEFAULT 'null',
        chat_history_json TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT NOT NULL,
        UNIQUE(site_id, user_id, page_file)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS archived_sites (
        site_id INTEGER PRIMARY KEY REFERENCES sites(id) ON DELETE CASCADE,
        archived_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        archived_at TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS task_questions (
        id SERIAL PRIMARY KEY,
        task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        idx INTEGER NOT NULL DEFAULT 0,
        question TEXT NOT NULL,
        is_critical INTEGER NOT NULL DEFAULT 1,
        answer TEXT NOT NULL DEFAULT '',
        answered_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        answered_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_task_questions_task_id ON task_questions(task_id)",
    """
    CREATE TABLE IF NOT EXISTS attempt_files (
        id SERIAL PRIMARY KEY,
        attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
        path TEXT NOT NULL,
        content_before TEXT NOT NULL DEFAULT '',
        content_after TEXT NOT NULL DEFAULT '',
        applied_at TEXT NOT NULL DEFAULT '',
        rolled_back_at TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_attempt_files_attempt_id ON attempt_files(attempt_id)",
)

_SQLITE_SCHEMA_SCRIPT = f"""
CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    domain TEXT DEFAULT '',
    description TEXT DEFAULT '',
    is_primary INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER DEFAULT 1 REFERENCES sites(id) ON DELETE CASCADE,
    in_chat INTEGER DEFAULT 0,
    source_message_id TEXT DEFAULT '',
    source_message TEXT NOT NULL,
    clarity TEXT DEFAULT 'новое',
    review_hint TEXT DEFAULT '',
    title TEXT DEFAULT '',
    page TEXT DEFAULT '',
    files_json TEXT DEFAULT '[]',
    change_desc TEXT DEFAULT '',
    expected_result TEXT DEFAULT '',
    acceptance_checks_json TEXT DEFAULT '[]',
    questions_json TEXT DEFAULT '[]',
    unresolved_critical_questions_json TEXT DEFAULT '[]',
    status TEXT DEFAULT 'draft' CHECK ({_STATUS_CHECK_SQL}),
    human_confirmed INTEGER DEFAULT 0,
    out_of_scope_warning TEXT DEFAULT '',
    accepted_commit_hash TEXT DEFAULT '',
    before_snapshot_json TEXT DEFAULT '{{}}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    mode TEXT DEFAULT 'demo',
    model_name TEXT DEFAULT 'Demo-Agent',
    summary TEXT DEFAULT '',
    changed_files_json TEXT DEFAULT '[]',
    out_of_scope_files_json TEXT DEFAULT '[]',
    proposed_files_json TEXT DEFAULT '{{}}',
    diff_text TEXT DEFAULT '',
    diff_files_json TEXT DEFAULT '[]',
    auto_checks_json TEXT DEFAULT '[]',
    reviewer_notes_json TEXT DEFAULT '[]',
    decision TEXT DEFAULT 'pending',
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    decided_at TEXT DEFAULT '',
    UNIQUE(task_id, number),
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    avatar_data TEXT NOT NULL DEFAULT '',
    settings_json TEXT NOT NULL DEFAULT '{{}}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS constructor_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL DEFAULT 1 REFERENCES sites(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    page_file TEXT NOT NULL DEFAULT 'index.html',
    changes_json TEXT NOT NULL DEFAULT '[]',
    generated_page_json TEXT NOT NULL DEFAULT 'null',
    chat_history_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    UNIQUE(site_id, user_id, page_file)
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT UNIQUE NOT NULL,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    user_id INTEGER,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    message TEXT NOT NULL,
    details_json TEXT DEFAULT '{{}}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_site_id ON tasks(site_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_attempts_task_id ON attempts(task_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_task_id ON audit_log(task_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS site_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL DEFAULT 1,
    task_id INTEGER,
    user_id INTEGER,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    message TEXT NOT NULL,
    details_json TEXT DEFAULT '{{}}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_site_audit_log_site_id ON site_audit_log(site_id);

CREATE TABLE IF NOT EXISTS archived_sites (
    site_id INTEGER PRIMARY KEY,
    archived_by INTEGER,
    archived_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS task_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL DEFAULT 0,
    question TEXT NOT NULL,
    is_critical INTEGER NOT NULL DEFAULT 1,
    answer TEXT NOT NULL DEFAULT '',
    answered_by INTEGER,
    created_at TEXT NOT NULL,
    answered_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_task_questions_task_id ON task_questions(task_id);

CREATE TABLE IF NOT EXISTS attempt_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES attempts(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    content_before TEXT NOT NULL DEFAULT '',
    content_after TEXT NOT NULL DEFAULT '',
    applied_at TEXT NOT NULL DEFAULT '',
    rolled_back_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_attempt_files_attempt_id ON attempt_files(attempt_id);
"""



# ---------------------------------------------------------------------------
# Защита учебного сайта «Центр „Открытый город“» от удаления и скрытия.
# «Удаление» сайта в панели реализовано как скрытие (запись в archived_sites),
# поэтому защита стоит и на DELETE FROM sites, и на INSERT INTO archived_sites.
# ---------------------------------------------------------------------------
PRIMARY_SITE_PROTECTED_MESSAGE = "Учебный сайт «Центр „Открытый город“» нельзя удалить."
PRIMARY_SITE_METADATA_PROTECTED_MESSAGE = (
    "Учебный сайт «Центр „Открытый город“» нельзя переименовать или сменить его домен в демо-режиме. "
    "Войдите в личный аккаунт или создайте свой сайт."
)
_PRIMARY_GUARD_FLAG = "allow_primary_site_removal"


def is_primary_site_record(site: Optional[Dict[str, Any]]) -> bool:
    """True, если запись сайта — основной учебный сайт (is_primary = 1 или slug open-city)."""
    if not site:
        return False
    try:
        is_primary = int(site.get("is_primary") or 0) == 1
    except (TypeError, ValueError):
        is_primary = bool(site.get("is_primary"))
    return is_primary or str(site.get("slug") or "") == PRIMARY_SITE_SLUG


def _install_primary_site_guards(conn: _DBConn) -> None:
    """Идемпотентно ставит триггеры БД, запрещающие удалить или скрыть учебный сайт."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS db_guard_flags (
            name TEXT PRIMARY KEY,
            enabled INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    if conn.backend == "postgresql":
        conn.execute(
            """
            CREATE OR REPLACE FUNCTION nm_protect_primary_site_delete() RETURNS trigger AS $$
            BEGIN
                IF (COALESCE(OLD.is_primary, 0) = 1 OR OLD.slug = 'open-city')
                   AND COALESCE((SELECT enabled FROM db_guard_flags WHERE name = 'allow_primary_site_removal'), 0) = 0 THEN
                    RAISE EXCEPTION 'Учебный сайт «Центр „Открытый город“» нельзя удалить.';
                END IF;
                RETURN OLD;
            END;
            $$ LANGUAGE plpgsql
            """
        )
        conn.execute(
            """
            CREATE OR REPLACE FUNCTION nm_protect_primary_site_archive() RETURNS trigger AS $$
            BEGIN
                IF EXISTS (
                       SELECT 1 FROM sites
                       WHERE id = NEW.site_id AND (COALESCE(is_primary, 0) = 1 OR slug = 'open-city')
                   )
                   AND COALESCE((SELECT enabled FROM db_guard_flags WHERE name = 'allow_primary_site_removal'), 0) = 0 THEN
                    RAISE EXCEPTION 'Учебный сайт «Центр „Открытый город“» нельзя удалить.';
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
            """
        )
        conn.execute("DROP TRIGGER IF EXISTS trg_protect_primary_site_delete ON sites")
        conn.execute(
            """
            CREATE TRIGGER trg_protect_primary_site_delete
            BEFORE DELETE ON sites
            FOR EACH ROW EXECUTE FUNCTION nm_protect_primary_site_delete()
            """
        )
        conn.execute("DROP TRIGGER IF EXISTS trg_protect_primary_site_archive ON archived_sites")
        conn.execute(
            """
            CREATE TRIGGER trg_protect_primary_site_archive
            BEFORE INSERT OR UPDATE ON archived_sites
            FOR EACH ROW EXECUTE FUNCTION nm_protect_primary_site_archive()
            """
        )
    else:
        guard_ok = (
            "NOT EXISTS (SELECT 1 FROM db_guard_flags "
            "WHERE name = 'allow_primary_site_removal' AND enabled = 1)"
        )
        conn.execute(
            f"""
            CREATE TRIGGER IF NOT EXISTS trg_protect_primary_site_delete
            BEFORE DELETE ON sites
            FOR EACH ROW
            WHEN (COALESCE(OLD.is_primary, 0) = 1 OR OLD.slug = 'open-city') AND {guard_ok}
            BEGIN
                SELECT RAISE(ABORT, 'Учебный сайт «Центр „Открытый город“» нельзя удалить.');
            END
            """
        )
        for event, suffix in (("INSERT", "archive"), ("UPDATE", "archive_update")):
            conn.execute(
                f"""
                CREATE TRIGGER IF NOT EXISTS trg_protect_primary_site_{suffix}
                BEFORE {event} ON archived_sites
                FOR EACH ROW
                WHEN EXISTS (
                    SELECT 1 FROM sites
                    WHERE id = NEW.site_id AND (COALESCE(is_primary, 0) = 1 OR slug = 'open-city')
                ) AND {guard_ok}
                BEGIN
                    SELECT RAISE(ABORT, 'Учебный сайт «Центр „Открытый город“» нельзя удалить.');
                END
                """
            )


def _set_primary_site_removal_allowed(conn: _DBConn, allowed: bool) -> None:
    """Служебный обход защиты только для полного сброса БД (reset_db)."""
    conn.execute(
        """
        INSERT INTO db_guard_flags (name, enabled) VALUES (?, ?)
        ON CONFLICT (name) DO UPDATE SET enabled = excluded.enabled
        """,
        (_PRIMARY_GUARD_FLAG, 1 if allowed else 0),
    )


def init_db() -> None:
    conn = get_conn()
    try:
        with conn:
            if conn.backend == "postgresql":
                for stmt in _PG_SCHEMA_STATEMENTS:
                    conn.execute(stmt)
                conn.execute("ALTER TABLE archived_sites ADD COLUMN IF NOT EXISTS archived_by INTEGER REFERENCES users(id) ON DELETE SET NULL")
                conn.execute("ALTER TABLE archived_sites ADD COLUMN IF NOT EXISTS archived_at TEXT NOT NULL DEFAULT ''")
                conn.execute("ALTER TABLE constructor_drafts ADD COLUMN IF NOT EXISTS chat_history_json TEXT NOT NULL DEFAULT '[]'")
                conn.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE SET NULL")
            else:
                conn.executescript(_SQLITE_SCHEMA_SCRIPT)
                # Мягкая миграция, если БД была создана ранее без site_id / in_chat
                cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
                if "site_id" not in cols:
                    conn.execute("ALTER TABLE tasks ADD COLUMN site_id INTEGER DEFAULT 1")
                if "user_id" not in cols:
                    conn.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER")
                arch_cols = {r[1] for r in conn.execute("PRAGMA table_info(archived_sites)").fetchall()}
                if "archived_by" not in arch_cols:
                    conn.execute("ALTER TABLE archived_sites ADD COLUMN archived_by INTEGER")
                if "archived_at" not in arch_cols:
                    conn.execute("ALTER TABLE archived_sites ADD COLUMN archived_at TEXT NOT NULL DEFAULT ''")
                draft_cols = {r[1] for r in conn.execute("PRAGMA table_info(constructor_drafts)").fetchall()}
                if "chat_history_json" not in draft_cols:
                    conn.execute("ALTER TABLE constructor_drafts ADD COLUMN chat_history_json TEXT NOT NULL DEFAULT '[]'")
                if "in_chat" not in cols:
                    conn.execute("ALTER TABLE tasks ADD COLUMN in_chat INTEGER DEFAULT 0")
                    conn.execute(
                        """
                        UPDATE tasks SET in_chat = 1
                        WHERE title != '' OR status != 'draft' OR source_message_id NOT LIKE 'T%'
                        """
                    )
                audit_cols = {r[1] for r in conn.execute("PRAGMA table_info(audit_log)").fetchall()}
                if "user_id" not in audit_cols:
                    conn.execute("ALTER TABLE audit_log ADD COLUMN user_id INTEGER")
                user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
                if "avatar_data" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN avatar_data TEXT NOT NULL DEFAULT ''")
                if "settings_json" not in user_cols:
                    conn.execute("ALTER TABLE users ADD COLUMN settings_json TEXT NOT NULL DEFAULT '{}'")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS site_owners (
                    site_id INTEGER PRIMARY KEY REFERENCES sites(id) ON DELETE CASCADE,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE
                )
            """)
            _backfill_stage1_tables(conn)
            _install_primary_site_guards(conn)
    finally:
        conn.close()


def _backfill_stage1_tables(conn: _DBConn) -> None:
    """Переносит вопросы и файлы попыток из JSON-полей в отдельные таблицы, если они ещё пустые."""
    ts = now_str()
    task_rows = conn.execute(
        "SELECT id, questions_json, unresolved_critical_questions_json, created_at FROM tasks"
    ).fetchall()
    for tr in task_rows:
        tid = int(tr["id"])
        has_q = conn.execute("SELECT 1 FROM task_questions WHERE task_id = ? LIMIT 1", (tid,)).fetchone()
        if has_q:
            continue
        try:
            qs = json.loads(tr["questions_json"] or "[]")
        except Exception:
            qs = []
        try:
            unres = json.loads(tr["unresolved_critical_questions_json"] or "[]")
        except Exception:
            unres = []
        unres_set = {str(x).strip() for x in unres if isinstance(x, str) and x.strip()}
        ordered = []
        for q in list(qs) + list(unres):
            if isinstance(q, str) and q.strip() and q.strip() not in ordered:
                ordered.append(q.strip())
        created = tr["created_at"] or ts
        for idx, qtext in enumerate(ordered):
            conn.execute(
                """
                INSERT INTO task_questions (task_id, idx, question, is_critical, answer, answered_by, created_at, answered_at)
                VALUES (?, ?, ?, ?, '', NULL, ?, '')
                """,
                (tid, idx, qtext, 1 if qtext in unres_set else 0, created),
            )

    att_rows = conn.execute(
        "SELECT id, proposed_files_json, decision, decided_at FROM attempts"
    ).fetchall()
    for ar in att_rows:
        aid = int(ar["id"])
        has_f = conn.execute("SELECT 1 FROM attempt_files WHERE attempt_id = ? LIMIT 1", (aid,)).fetchone()
        if has_f:
            continue
        try:
            proposed = json.loads(ar["proposed_files_json"] or "{}")
        except Exception:
            proposed = {}
        if not isinstance(proposed, dict):
            continue
        applied_at = (ar["decided_at"] or ts) if ar["decision"] == "accepted" else ""
        for path, content in proposed.items():
            conn.execute(
                """
                INSERT INTO attempt_files (attempt_id, path, content_before, content_after, applied_at, rolled_back_at)
                VALUES (?, ?, '', ?, ?, '')
                """,
                (aid, str(path), str(content or ""), applied_at),
            )

def seed_preset_messages() -> None:
    init_db()
    conn = get_conn()
    try:
        with conn:
            ts = now_str()
            # 1. Основной учебный сайт
            site_row = conn.execute("SELECT id FROM sites WHERE slug = ?", (PRIMARY_SITE_SLUG,)).fetchone()
            if not site_row:
                primary_id = conn.insert_returning_id(
                    """
                    INSERT INTO sites (slug, name, domain, description, is_primary, created_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (
                        PRIMARY_SITE_SLUG,
                        "Центр «Открытый город»",
                        "open-city.local",
                        "Учебный сайт кейса Notamedia (каталог занятий, карточка, запись, о центре)",
                        ts,
                    ),
                )
            else:
                primary_id = site_row["id"]

            # 2. Учебные сообщения T1-T8
            count = conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE site_id = ?", (primary_id,)).fetchone()[0]
            if count == 0:
                if MESSAGES_PATH.exists():
                    messages = json.loads(MESSAGES_PATH.read_text(encoding="utf-8"))
                else:
                    messages = DEFAULT_PRESET_MESSAGES
                for m in messages:
                    task_id = conn.insert_returning_id(
                        """
                        INSERT INTO tasks (
                            site_id, in_chat, source_message_id, source_message, clarity, review_hint,
                            files_json, status, created_at, updated_at
                        ) VALUES (?, 0, ?, ?, ?, ?, ?, 'draft', ?, ?)
                        """,
                        (
                            primary_id,
                            m.get("id", ""),
                            m.get("message", ""),
                            m.get("clarity", ""),
                            m.get("review_hint", ""),
                            json.dumps(m.get("files_hint", []), ensure_ascii=False),
                            ts,
                            ts,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO audit_log (task_id, event_type, actor, message, details_json, created_at)
                        VALUES (?, 'message_received', 'Заказчик', ?, ?, ?)
                        """,
                        (
                            task_id,
                            f"Получено учебное сообщение {m.get('id', '')}: «{m.get('message', '')}»",
                            json.dumps({"clarity": m.get("clarity", "")}, ensure_ascii=False),
                            ts,
                        ),
                    )
    finally:
        conn.close()


def reset_demo_study_site() -> Dict[str, Any]:
    """Сбрасывает только учебный сайт (open-city) к исходным пресетам, не трогая других пользователей и сайты."""
    init_db()
    conn = get_conn()
    deleted_task_ids: List[int] = []
    backend = conn.backend
    try:
        with conn:
            site_row = conn.execute("SELECT id FROM sites WHERE slug = ?", (PRIMARY_SITE_SLUG,)).fetchone()
            if site_row:
                site_id = int(site_row["id"])
                task_rows = conn.execute("SELECT id FROM tasks WHERE site_id = ?", (site_id,)).fetchall()
                deleted_task_ids = [int(r["id"]) for r in task_rows]
                conn.execute(
                    "DELETE FROM attempt_files WHERE attempt_id IN ("
                    "SELECT id FROM attempts WHERE task_id IN (SELECT id FROM tasks WHERE site_id = ?))",
                    (site_id,),
                )
                conn.execute(
                    "DELETE FROM task_questions WHERE task_id IN (SELECT id FROM tasks WHERE site_id = ?)",
                    (site_id,),
                )
                conn.execute(
                    "DELETE FROM audit_log WHERE task_id IN (SELECT id FROM tasks WHERE site_id = ?)",
                    (site_id,),
                )
                conn.execute(
                    "DELETE FROM attempts WHERE task_id IN (SELECT id FROM tasks WHERE site_id = ?)",
                    (site_id,),
                )
                conn.execute("DELETE FROM tasks WHERE site_id = ?", (site_id,))
                conn.execute("DELETE FROM constructor_drafts WHERE site_id = ?", (site_id,))
                conn.execute("DELETE FROM site_audit_log WHERE site_id = ?", (site_id,))
                conn.execute("DELETE FROM archived_sites WHERE site_id = ?", (site_id,))
                conn.execute(
                    """
                    UPDATE sites
                    SET name = ?, domain = ?, description = ?, is_primary = 1
                    WHERE id = ?
                    """,
                    (
                        "Центр «Открытый город»",
                        "open-city.local",
                        "Учебный сайт кейса Notamedia (каталог занятий, карточка, запись, о центре)",
                        site_id,
                    ),
                )
    finally:
        conn.close()

    seed_preset_messages()

    conn = get_conn()
    try:
        with conn:
            site_row = conn.execute("SELECT id FROM sites WHERE slug = ?", (PRIMARY_SITE_SLUG,)).fetchone()
            primary_id = int(site_row["id"]) if site_row else 1
            conn.execute(
                """
                INSERT INTO site_audit_log (site_id, task_id, user_id, event_type, actor, message, details_json, created_at)
                VALUES (?, NULL, NULL, 'demo_site_reset', 'Администратор (CLI)', ?, ?, ?)
                """,
                (
                    primary_id,
                    "Учебный сайт «Центр „Открытый город“» сброшен к исходному состоянию.",
                    json.dumps({"deleted_tasks": len(deleted_task_ids)}, ensure_ascii=False),
                    now_str(),
                ),
            )
    finally:
        conn.close()

    return {
        "site_id": primary_id,
        "deleted_task_ids": deleted_task_ids,
        "backend": backend,
    }


def reset_db() -> None:
    init_db()
    conn = get_conn()
    try:
        with conn:
            _set_primary_site_removal_allowed(conn, True)
            if conn.backend == "postgresql":
                conn.execute("TRUNCATE TABLE attempt_files, task_questions, archived_sites, constructor_drafts, site_audit_log, audit_log, attempts, tasks, sites RESTART IDENTITY CASCADE")
            else:
                conn.execute("DELETE FROM attempt_files")
                conn.execute("DELETE FROM task_questions")
                conn.execute("DELETE FROM archived_sites")
                conn.execute("DELETE FROM constructor_drafts")
                conn.execute("DELETE FROM site_audit_log")
                conn.execute("DELETE FROM audit_log")
                conn.execute("DELETE FROM attempts")
                conn.execute("DELETE FROM tasks")
                conn.execute("DELETE FROM sites")
                has_seq = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sqlite_sequence'"
                ).fetchone()
                if has_seq:
                    conn.execute(
                        "DELETE FROM sqlite_sequence WHERE name IN ('sites', 'tasks', 'attempts', 'audit_log', 'task_questions', 'attempt_files')"
                    )
            _set_primary_site_removal_allowed(conn, False)
    finally:
        conn.close()
    seed_preset_messages()


def list_archived_site_ids() -> set:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT site_id FROM archived_sites").fetchall()
        return {int(r["site_id"]) for r in rows}
    finally:
        conn.close()


def archive_site(site_id: int, user_id: Optional[int] = None) -> None:
    if is_primary_site_record(get_site(int(site_id))):
        raise ValueError(PRIMARY_SITE_PROTECTED_MESSAGE)
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO archived_sites (site_id, archived_by, archived_at)
                VALUES (?, ?, ?)
                ON CONFLICT (site_id) DO NOTHING
                """,
                (int(site_id), user_id, now_str()),
            )
    finally:
        conn.close()


def delete_site(site_id: int) -> None:
    """Физически удаляет сайт из таблицы sites. Учебный сайт удалить нельзя."""
    site_id = int(site_id)
    if is_primary_site_record(get_site(site_id)):
        raise ValueError(PRIMARY_SITE_PROTECTED_MESSAGE)
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM archived_sites WHERE site_id = ?", (site_id,))
            conn.execute("DELETE FROM sites WHERE id = ?", (site_id,))
    finally:
        conn.close()


def list_sites() -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM sites ORDER BY is_primary DESC, id ASC").fetchall()
        sites = []
        for r in rows:
            sid = r["id"]
            slug = r["slug"]
            t_rows = conn.execute("SELECT status, in_chat FROM tasks WHERE site_id = ?", (sid,)).fetchall()
            accepted = sum(1 for t in t_rows if t["status"] == "accepted")
            active_in_chat = sum(1 for t in t_rows if t["in_chat"])
            pending_review = sum(1 for t in t_rows if t["status"] == "review")
            sites.append(
                {
                    "id": sid,
                    "slug": slug,
                    "name": r["name"],
                    "domain": r["domain"],
                    "description": r["description"],
                    "is_primary": bool(r["is_primary"]),
                    "allowed_files": get_site_allowed_files(slug),
                    "total_tasks": len(t_rows),
                    "active_in_chat": active_in_chat,
                    "accepted_count": accepted,
                    "pending_review": pending_review,
                    "created_at": r["created_at"],
                }
            )
        return sites
    finally:
        conn.close()


def get_site(site_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        r = conn.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
        if not r:
            return None
        return {
            "id": r["id"],
            "slug": r["slug"],
            "name": r["name"],
            "domain": r["domain"],
            "description": r["description"],
            "is_primary": bool(r["is_primary"]),
            "allowed_files": get_site_allowed_files(r["slug"]),
            "created_at": r["created_at"],
        }
    finally:
        conn.close()


def create_site(name: str, domain: str = "", description: str = "", owner_user_id: Optional[int] = None) -> Dict[str, Any]:
    conn = get_conn()
    try:
        base_slug = sanitize_slug(domain.split(".")[0] if domain else name)
        slug = base_slug
        n = 2
        while conn.execute("SELECT 1 FROM sites WHERE slug = ?", (slug,)).fetchone():
            slug = f"{base_slug}-{n}"
            n += 1
        dom = domain.strip() or f"{slug}.local"
        ts = now_str()
        with conn:
            site_id = conn.insert_returning_id(
                """
                INSERT INTO sites (slug, name, domain, description, is_primary, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (slug, name.strip(), dom, description.strip() or "Подключённый клиентский сайт", ts),
            )
            if owner_user_id is not None:
                conn.execute("INSERT INTO site_owners (site_id, user_id) VALUES (?, ?)", (site_id, owner_user_id))
        return get_site(site_id)
    finally:
        conn.close()


def update_site_domain(site_id: int, domain: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        with conn:
            conn.execute("UPDATE sites SET domain = ? WHERE id = ?", ((domain or "").strip()[:120], int(site_id)))
        return get_site(int(site_id))
    finally:
        conn.close()


def rename_site(site_id: int, new_name: str) -> Optional[Dict[str, Any]]:
    clean = (new_name or "").strip()[:120]
    if not clean:
        raise ValueError("Название сайта не может быть пустым.")
    conn = get_conn()
    try:
        with conn:
            conn.execute("UPDATE sites SET name = ? WHERE id = ?", (clean, int(site_id)))
        return get_site(int(site_id))
    finally:
        conn.close()


def add_audit(
    task_id: int,
    event_type: str,
    actor: str,
    message: str,
    details: Optional[dict] = None,
    user_id: Optional[int] = None,
) -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO audit_log (task_id, user_id, event_type, actor, message, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    user_id,
                    event_type,
                    actor,
                    message,
                    json.dumps(details or {}, ensure_ascii=False),
                    now_str(),
                ),
            )
    finally:
        conn.close()


def add_site_audit(
    site_id: int,
    event_type: str,
    actor: str,
    message: str,
    details: Optional[dict] = None,
    user_id: Optional[int] = None,
    task_id: Optional[int] = None,
) -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO site_audit_log (site_id, task_id, user_id, event_type, actor, message, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(site_id or 1),
                    task_id,
                    user_id,
                    event_type,
                    actor,
                    message,
                    json.dumps(details or {}, ensure_ascii=False),
                    now_str(),
                ),
            )
    finally:
        conn.close()


def list_site_audit(site_id: int, limit: int = 150, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        sid = int(site_id or 1)
        task_rows = conn.execute(
            """
            SELECT a.id, a.task_id, a.user_id, a.event_type, a.actor, a.message, a.details_json, a.created_at,
                   t.title AS task_title, t.source_message_id AS task_code
            FROM audit_log a
            JOIN tasks t ON t.id = a.task_id
            WHERE t.site_id = ? AND (? IS NULL OR a.user_id = ? OR (a.user_id IS NULL AND t.user_id = ?))
            ORDER BY a.created_at DESC, a.id DESC
            LIMIT ?
            """,
            (sid, user_id, user_id, user_id, limit),
        ).fetchall()
        site_rows = conn.execute(
            """
            SELECT s.id, s.task_id, s.user_id, s.event_type, s.actor, s.message, s.details_json, s.created_at,
                   '' AS task_title, '' AS task_code
            FROM site_audit_log s
            WHERE s.site_id = ? AND (? IS NULL OR s.user_id = ?)
            ORDER BY s.created_at DESC, s.id DESC
            LIMIT ?
            """,
            (sid, user_id, user_id, limit),
        ).fetchall()
        items: List[Dict[str, Any]] = []
        for r in list(task_rows) + list(site_rows):
            try:
                det = json.loads(r["details_json"] or "{}")
            except Exception:
                det = {}
            items.append(
                {
                    "id": r["id"],
                    "task_id": r["task_id"],
                    "user_id": r["user_id"],
                    "event_type": r["event_type"],
                    "actor": r["actor"],
                    "message": r["message"],
                    "details": det,
                    "created_at": r["created_at"],
                    "task_title": r["task_title"] or r["task_code"] or (f"Задача #{r['task_id']}" if r["task_id"] else "Конструктор"),
                }
            )
        items.sort(key=lambda x: (str(x.get("created_at") or ""), int(x.get("id") or 0)), reverse=True)
        return items[:limit]
    finally:
        conn.close()


def _row_to_task(row: Any, site_slug: str = PRIMARY_SITE_SLUG) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "site_id": row["site_id"] or 1,
        "site_slug": site_slug,
        "in_chat": bool(row["in_chat"]),
        "source_message_id": row["source_message_id"],
        "source_message": row["source_message"],
        "clarity": row["clarity"],
        "review_hint": row["review_hint"],
        "title": row["title"],
        "page": row["page"],
        "files": json.loads(row["files_json"] or "[]"),
        "change": row["change_desc"],
        "expected_result": row["expected_result"],
        "acceptance_checks": json.loads(row["acceptance_checks_json"] or "[]"),
        "questions": json.loads(row["questions_json"] or "[]"),
        "unresolved_critical_questions": json.loads(row["unresolved_critical_questions_json"] or "[]"),
        "status": row["status"],
        "human_confirmed": bool(row["human_confirmed"]),
        "out_of_scope_warning": row["out_of_scope_warning"],
        "accepted_commit_hash": row["accepted_commit_hash"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _row_to_attempt(row: Any, site_slug: str = PRIMARY_SITE_SLUG) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "task_id": row["task_id"],
        "number": row["number"],
        "mode": row["mode"],
        "model_name": row["model_name"],
        "summary": row["summary"],
        "changed_files": json.loads(row["changed_files_json"] or "[]"),
        "out_of_scope_files": json.loads(row["out_of_scope_files_json"] or "[]"),
        "diff": row["diff_text"],
        "diff_files": json.loads(row["diff_files_json"] or "[]"),
        "auto_checks": json.loads(row["auto_checks_json"] or "[]"),
        "reviewer_notes": json.loads(row["reviewer_notes_json"] or "[]"),
        "decision": row["decision"],
        "comment": row["comment"],
        "created_at": row["created_at"],
        "decided_at": row["decided_at"],
        "staging_url_prefix": f"/site/s/{site_slug}/staging/{row['task_id']}/{row['number']}",
    }


def list_tasks(site_id: Optional[int] = None, include_details: bool = False, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        slug_map = {r["id"]: r["slug"] for r in conn.execute("SELECT id, slug FROM sites").fetchall()}
        if site_id is not None and user_id is not None:
            rows = conn.execute("SELECT * FROM tasks WHERE site_id = ? AND (user_id = ? OR user_id IS NULL) ORDER BY id ASC", (site_id, user_id)).fetchall()
        elif site_id is not None:
            rows = conn.execute("SELECT * FROM tasks WHERE site_id = ? ORDER BY id ASC", (site_id,)).fetchall()
        elif user_id is not None:
            rows = conn.execute("SELECT * FROM tasks WHERE (user_id = ? OR user_id IS NULL) ORDER BY id ASC", (user_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks ORDER BY id ASC").fetchall()
        author_ids = set()
        for r in rows:
            try:
                if "user_id" in r.keys() and r["user_id"] is not None:
                    author_ids.add(int(r["user_id"]))
            except (KeyError, IndexError, TypeError, ValueError):
                pass
        authors = {}
        if author_ids:
            placeholders = ",".join(["?"] * len(author_ids))
            for u in conn.execute(
                f"SELECT id, name, avatar_data FROM users WHERE id IN ({placeholders})", tuple(sorted(author_ids))
            ).fetchall():
                authors[int(u["id"])] = {"id": int(u["id"]), "name": u["name"] or "", "avatar": u["avatar_data"] or ""}
        tasks = []
        for r in rows:
            slug = slug_map.get(r["site_id"] or 1, PRIMARY_SITE_SLUG)
            t = _row_to_task(r, slug)
            try:
                uid = r["user_id"] if "user_id" in r.keys() else None
            except (KeyError, IndexError):
                uid = None
            t["user_id"] = int(uid) if uid is not None else None
            t["author"] = authors.get(int(uid)) if uid is not None else None
            if include_details:
                att_rows = conn.execute(
                    "SELECT * FROM attempts WHERE task_id = ? ORDER BY number ASC", (t["id"],)
                ).fetchall()
                t["attempts"] = [_row_to_attempt(a, slug) for a in att_rows]
                t["attempts_count"] = len(att_rows)
                log_rows = conn.execute(
                    "SELECT * FROM audit_log WHERE task_id = ? ORDER BY id DESC", (t["id"],)
                ).fetchall()
                t["audit_log"] = [
                    {
                        "id": l["id"],
                        "event_type": l["event_type"],
                        "actor": l["actor"],
                        "message": l["message"],
                        "details": json.loads(l["details_json"] or "{}"),
                        "created_at": l["created_at"],
                    }
                    for l in log_rows
                ]
            else:
                att_count = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM attempts WHERE task_id = ?", (t["id"],)
                ).fetchone()[0]
                t["attempts_count"] = att_count
            tasks.append(t)
        return tasks
    finally:
        conn.close()


def get_task_detail(task_id: int, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        if user_id is not None:
            row_uid = row["user_id"] if "user_id" in row.keys() else None
            if row_uid is not None and int(row_uid) != int(user_id):
                return None
        srow = conn.execute("SELECT slug FROM sites WHERE id = ?", (row["site_id"] or 1,)).fetchone()
        slug = srow["slug"] if srow else PRIMARY_SITE_SLUG
        task = _row_to_task(row, slug)
        row_author_id = row["user_id"] if "user_id" in row.keys() else None
        task["user_id"] = int(row_author_id) if row_author_id is not None else None
        task["author"] = None
        if row_author_id is not None:
            urow = conn.execute("SELECT id, name, avatar_data FROM users WHERE id = ?", (int(row_author_id),)).fetchone()
            if urow:
                task["author"] = {"id": int(urow["id"]), "name": urow["name"] or "", "avatar": urow["avatar_data"] or ""}
        att_rows = conn.execute(
            "SELECT * FROM attempts WHERE task_id = ? ORDER BY number ASC", (task_id,)
        ).fetchall()
        task["attempts"] = [_row_to_attempt(a, slug) for a in att_rows]
        log_rows = conn.execute(
            "SELECT * FROM audit_log WHERE task_id = ? ORDER BY id DESC", (task_id,)
        ).fetchall()
        task["audit_log"] = [
            {
                "id": l["id"],
                "event_type": l["event_type"],
                "actor": l["actor"],
                "message": l["message"],
                "details": json.loads(l["details_json"] or "{}"),
                "created_at": l["created_at"],
            }
            for l in log_rows
        ]
        return task
    finally:
        conn.close()


def get_attempt(task_id: int, attempt_num: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM attempts WHERE task_id = ? AND number = ?",
            (task_id, attempt_num),
        ).fetchone()
        if not row:
            return None
        return _row_to_attempt(row)
    finally:
        conn.close()


def get_attempt_proposed_files(task_id: int, attempt_num: int) -> Optional[Dict[str, str]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, proposed_files_json FROM attempts WHERE task_id = ? AND number = ?",
            (task_id, attempt_num),
        ).fetchone()
        if not row:
            return None
        file_rows = conn.execute(
            "SELECT path, content_after FROM attempt_files WHERE attempt_id = ? ORDER BY id ASC",
            (row["id"],),
        ).fetchall()
        if file_rows:
            return {r["path"]: r["content_after"] for r in file_rows}
        return json.loads(row["proposed_files_json"] or "{}")
    finally:
        conn.close()


def list_task_questions(task_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, task_id, idx, question, is_critical, answer, answered_by, created_at, answered_at "
            "FROM task_questions WHERE task_id = ? ORDER BY idx ASC, id ASC",
            (task_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "task_id": r["task_id"],
                "idx": r["idx"],
                "question": r["question"],
                "is_critical": bool(r["is_critical"]),
                "answer": r["answer"] or "",
                "answered_by": r["answered_by"],
                "created_at": r["created_at"],
                "answered_at": r["answered_at"] or "",
            }
            for r in rows
        ]
    finally:
        conn.close()


def _sync_task_questions_conn(conn: _DBConn, task_id: int, questions: List[str], unresolved: List[str]) -> None:
    existing = conn.execute(
        "SELECT question, answer, answered_by, created_at, answered_at FROM task_questions WHERE task_id = ?",
        (task_id,),
    ).fetchall()
    prev_map = {r["question"]: r for r in existing}
    unres_set = {str(x).strip() for x in (unresolved or []) if isinstance(x, str) and x.strip()}
    ordered = []
    for q in list(questions or []) + list(unresolved or []):
        if isinstance(q, str) and q.strip() and q.strip() not in ordered:
            ordered.append(q.strip())
    # Сохраняем также уже отвеченные вопросы, если их нет в новом списке
    for q_text, prev in prev_map.items():
        if (prev["answer"] or "").strip() and q_text not in ordered:
            ordered.append(q_text)
    conn.execute("DELETE FROM task_questions WHERE task_id = ?", (task_id,))
    ts = now_str()
    for idx, qtext in enumerate(ordered):
        prev = prev_map.get(qtext)
        conn.execute(
            """
            INSERT INTO task_questions (task_id, idx, question, is_critical, answer, answered_by, created_at, answered_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                idx,
                qtext,
                1 if qtext in unres_set else 0,
                prev["answer"] if prev else "",
                prev["answered_by"] if prev else None,
                prev["created_at"] if prev else ts,
                prev["answered_at"] if prev else "",
            ),
        )


def record_task_question_answers(task_id: int, answers: List[Dict[str, Any]], user_id: Optional[int] = None) -> None:
    if not answers:
        return
    ts = now_str()
    conn = get_conn()
    try:
        with conn:
            for item in answers:
                qtext = str(item.get("question") or "").strip()
                ans = str(item.get("answer") or "").strip()[:1600]
                if not qtext or not ans:
                    continue
                row = conn.execute(
                    "SELECT id FROM task_questions WHERE task_id = ? AND question = ? LIMIT 1",
                    (task_id, qtext),
                ).fetchone()
                if row:
                    conn.execute(
                        "UPDATE task_questions SET answer = ?, answered_by = ?, answered_at = ?, is_critical = 0 WHERE id = ?",
                        (ans, user_id, ts, row["id"]),
                    )
                else:
                    max_idx = conn.execute(
                        "SELECT COALESCE(MAX(idx), -1) FROM task_questions WHERE task_id = ?",
                        (task_id,),
                    ).fetchone()[0]
                    conn.execute(
                        """
                        INSERT INTO task_questions (task_id, idx, question, is_critical, answer, answered_by, created_at, answered_at)
                        VALUES (?, ?, ?, 0, ?, ?, ?, ?)
                        """,
                        (task_id, int(max_idx) + 1, qtext, ans, user_id, ts, ts),
                    )
    finally:
        conn.close()


def list_attempt_files(attempt_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, attempt_id, path, content_before, content_after, applied_at, rolled_back_at "
            "FROM attempt_files WHERE attempt_id = ? ORDER BY id ASC",
            (attempt_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "attempt_id": r["attempt_id"],
                "path": r["path"],
                "content_before": r["content_before"] or "",
                "content_after": r["content_after"] or "",
                "applied_at": r["applied_at"] or "",
                "rolled_back_at": r["rolled_back_at"] or "",
            }
            for r in rows
        ]
    finally:
        conn.close()


def mark_attempt_files_applied(task_id: int, attempt_num: int, before_snapshot: Optional[Dict[str, str]] = None) -> None:
    ts = now_str()
    conn = get_conn()
    try:
        with conn:
            row = conn.execute(
                "SELECT id FROM attempts WHERE task_id = ? AND number = ?",
                (task_id, attempt_num),
            ).fetchone()
            if not row:
                return
            att_id = row["id"]
            conn.execute("UPDATE attempt_files SET applied_at = ? WHERE attempt_id = ?", (ts, att_id))
            if isinstance(before_snapshot, dict):
                for path, before_txt in before_snapshot.items():
                    conn.execute(
                        "UPDATE attempt_files SET content_before = ? WHERE attempt_id = ? AND path = ?",
                        (str(before_txt or ""), att_id, str(path)),
                    )
    finally:
        conn.close()


def mark_task_attempt_files_rolled_back(task_id: int) -> None:
    ts = now_str()
    conn = get_conn()
    try:
        with conn:
            att_rows = conn.execute(
                "SELECT id FROM attempts WHERE task_id = ? AND decision = 'accepted'",
                (task_id,),
            ).fetchall()
            for r in att_rows:
                conn.execute(
                    "UPDATE attempt_files SET rolled_back_at = ? WHERE attempt_id = ? AND rolled_back_at = ''",
                    (ts, r["id"]),
                )
    finally:
        conn.close()


def get_task_rollback_data(task_id: int) -> tuple[str, Dict[str, str]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT accepted_commit_hash, before_snapshot_json FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if not row:
            return "", {}
        return row["accepted_commit_hash"] or "", json.loads(row["before_snapshot_json"] or "{}")
    finally:
        conn.close()


def create_custom_task(
    message: str,
    site_id: int = 1,
    actor: str = "Заказчик",
    user_id: Optional[int] = None,
) -> int:
    ts = now_str()
    conn = get_conn()
    try:
        with conn:
            count = conn.execute("SELECT COUNT(*) AS cnt FROM tasks WHERE site_id = ?", (site_id,)).fetchone()[0]
            msg_id = f"C{count + 1}"
            task_id = conn.insert_returning_id(
                """
                INSERT INTO tasks (
                    site_id, user_id, in_chat, source_message_id, source_message, clarity, status, created_at, updated_at
                ) VALUES (?, ?, 1, ?, ?, 'запрос в чате', 'draft', ?, ?)
                """,
                (site_id, user_id, msg_id, message.strip(), ts, ts),
            )
            conn.execute(
                """
                INSERT INTO audit_log (task_id, user_id, event_type, actor, message, details_json, created_at)
                VALUES (?, ?, 'message_received', ?, ?, '{}', ?)
                """,
                (task_id, user_id, actor, f"Новое сообщение {msg_id}: «{message.strip()}»", ts),
            )
            return task_id
    finally:
        conn.close()


def update_task_fields(task_id: int, payload: Dict[str, Any]) -> None:
    allowed_map = {
        "in_chat": "in_chat",
        "title": "title",
        "page": "page",
        "files": "files_json",
        "change": "change_desc",
        "expected_result": "expected_result",
        "acceptance_checks": "acceptance_checks_json",
        "questions": "questions_json",
        "unresolved_critical_questions": "unresolved_critical_questions_json",
        "status": "status",
        "human_confirmed": "human_confirmed",
        "out_of_scope_warning": "out_of_scope_warning",
        "accepted_commit_hash": "accepted_commit_hash",
        "before_snapshot": "before_snapshot_json",
    }
    sets = []
    vals = []
    for k, col in allowed_map.items():
        if k in payload:
            v = payload[k]
            if col == "status" and v not in VALID_TASK_STATUSES:
                raise ValueError(f"Недопустимый статус задачи: {v}")
            if col.endswith("_json"):
                v = json.dumps(v, ensure_ascii=False)
            elif col in ("human_confirmed", "in_chat"):
                v = 1 if v else 0
            sets.append(f"{col} = ?")
            vals.append(v)
    if not sets:
        return
    sets.append("updated_at = ?")
    vals.append(now_str())
    vals.append(task_id)
    conn = get_conn()
    try:
        with conn:
            conn.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?", vals)
            if "questions" in payload or "unresolved_critical_questions" in payload:
                cur = conn.execute(
                    "SELECT questions_json, unresolved_critical_questions_json FROM tasks WHERE id = ?",
                    (task_id,),
                ).fetchone()
                if cur:
                    _sync_task_questions_conn(
                        conn,
                        task_id,
                        json.loads(cur["questions_json"] or "[]"),
                        json.loads(cur["unresolved_critical_questions_json"] or "[]"),
                    )
    finally:
        conn.close()


def insert_attempt(
    task_id: int,
    mode: str,
    model_name: str,
    summary: str,
    changed_files: List[str],
    out_of_scope_files: List[str],
    proposed_files: Dict[str, str],
    diff_text: str,
    diff_files: List[dict],
    auto_checks: List[dict],
    reviewer_notes: List[dict],
    base_files: Optional[Dict[str, str]] = None,
) -> int:
    conn = get_conn()
    try:
        with conn:
            last_num = conn.execute(
                "SELECT COALESCE(MAX(number), 0) AS max_num FROM attempts WHERE task_id = ?", (task_id,)
            ).fetchone()[0]
            num = last_num + 1
            att_id = conn.insert_returning_id(
                """
                INSERT INTO attempts (
                    task_id, number, mode, model_name, summary,
                    changed_files_json, out_of_scope_files_json, proposed_files_json,
                    diff_text, diff_files_json, auto_checks_json, reviewer_notes_json,
                    decision, comment, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', '', ?)
                """,
                (
                    task_id,
                    num,
                    mode,
                    model_name,
                    summary,
                    json.dumps(changed_files, ensure_ascii=False),
                    json.dumps(out_of_scope_files, ensure_ascii=False),
                    json.dumps(proposed_files, ensure_ascii=False),
                    diff_text,
                    json.dumps(diff_files, ensure_ascii=False),
                    json.dumps(auto_checks, ensure_ascii=False),
                    json.dumps(reviewer_notes, ensure_ascii=False),
                    now_str(),
                ),
            )
            bf = base_files if isinstance(base_files, dict) else {}
            for path, content in (proposed_files or {}).items():
                conn.execute(
                    """
                    INSERT INTO attempt_files (attempt_id, path, content_before, content_after, applied_at, rolled_back_at)
                    VALUES (?, ?, ?, ?, '', '')
                    """,
                    (att_id, str(path), str(bf.get(path, "")), str(content or "")),
                )
            return num
    finally:
        conn.close()


def update_attempt_decision(task_id: int, attempt_num: int, decision: str, comment: str = "") -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                UPDATE attempts
                SET decision = ?, comment = ?, decided_at = ?
                WHERE task_id = ? AND number = ?
                """,
                (decision, comment, now_str(), task_id, attempt_num),
            )
    finally:
        conn.close()


def compute_stats(site_id: Optional[int] = None, user_id: Optional[int] = None) -> Dict[str, Any]:
    conn = get_conn()
    try:
        if site_id is not None and user_id is not None:
            tasks = conn.execute(
                "SELECT * FROM tasks WHERE site_id = ? AND (user_id = ? OR user_id IS NULL)", (site_id, user_id)
            ).fetchall()
            t_ids = [t["id"] for t in tasks]
            if t_ids:
                qmarks = ",".join("?" for _ in t_ids)
                attempts = conn.execute(f"SELECT * FROM attempts WHERE task_id IN ({qmarks})", t_ids).fetchall()
            else:
                attempts = []
        elif site_id is not None:
            tasks = conn.execute("SELECT * FROM tasks WHERE site_id = ?", (site_id,)).fetchall()
            t_ids = [t["id"] for t in tasks]
            if t_ids:
                qmarks = ",".join("?" for _ in t_ids)
                attempts = conn.execute(f"SELECT * FROM attempts WHERE task_id IN ({qmarks})", t_ids).fetchall()
            else:
                attempts = []
        else:
            tasks = conn.execute("SELECT * FROM tasks").fetchall()
            attempts = conn.execute("SELECT * FROM attempts").fetchall()
    finally:
        conn.close()

    total_tasks = len(tasks)
    accepted_tasks = [t for t in tasks if t["status"] == "accepted"]
    rolled_back_tasks = [t for t in tasks if t["status"] == "rolled_back"]
    declined_tasks = [t for t in tasks if t["status"] == "declined"]
    stopped_on_questions = [
        t
        for t in tasks
        if len(json.loads(t["unresolved_critical_questions_json"] or "[]")) > 0
        or t["status"] == "declined"
    ]

    att_by_task: Dict[int, List[Any]] = {}
    for a in attempts:
        att_by_task.setdefault(a["task_id"], []).append(a)

    accepted_first_try = 0
    attempts_for_done = []
    for t in accepted_tasks + rolled_back_tasks:
        t_atts = att_by_task.get(t["id"], [])
        if t_atts:
            attempts_for_done.append(len(t_atts))
            if t["status"] == "accepted" and len(t_atts) == 1:
                accepted_first_try += 1

    rejection_comments = [
        a["comment"].strip()
        for a in attempts
        if a["decision"] == "rejected" and a["comment"] and a["comment"].strip()
    ]

    avg_attempts = round(sum(attempts_for_done) / len(attempts_for_done), 2) if attempts_for_done else 0.0
    return {
        "total_tasks": total_tasks,
        "accepted_count": len(accepted_tasks),
        "rolled_back_count": len(rolled_back_tasks),
        "declined_count": len(declined_tasks),
        "stopped_on_clarification": len(stopped_on_questions),
        "accepted_first_try": accepted_first_try,
        "total_attempts": len(attempts),
        "avg_attempts": avg_attempts,
        "rejection_reasons": rejection_comments[:10],
        **compute_panel_stats(tasks, attempts),
    }


def _stats_json_list(raw: Any) -> List[Any]:
    try:
        val = json.loads(raw or "[]")
        return val if isinstance(val, list) else []
    except Exception:
        return []


def _normalize_reason(text: Any) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    s = s.strip(" .!;:,«»\"'").strip()
    return s


def compute_panel_stats(tasks: List[Any], attempts: List[Any]) -> Dict[str, Any]:
    """Дополнительные метрики «Панели статистики» (считаются по уже выбранным задачам)."""
    accepted = [t for t in tasks if t["status"] == "accepted"]
    att_by_task: Dict[int, List[Any]] = {}
    for a in attempts:
        att_by_task.setdefault(a["task_id"], []).append(a)

    first_try = 0
    for t in accepted:
        t_atts = sorted(att_by_task.get(t["id"], []), key=lambda a: a["number"])
        if not t_atts:
            # Правка принята без отдельных попыток агента — считаем первой попыткой.
            first_try += 1
            continue
        accepted_att = [a for a in t_atts if a["decision"] == "accepted"]
        if accepted_att:
            if min(a["number"] for a in accepted_att) <= 1:
                first_try += 1
        elif len(t_atts) <= 1:
            first_try += 1
    first_try_pct = round(100.0 * first_try / len(accepted), 1) if accepted else 0.0

    with_attempts = [len(att_by_task.get(t["id"], [])) for t in tasks if att_by_task.get(t["id"])]
    avg_attempts_all = round(sum(with_attempts) / len(with_attempts), 2) if with_attempts else 0.0

    reason_counts: Dict[str, Dict[str, Any]] = {}

    def _add_reason(raw: Any, kind: str) -> None:
        norm = _normalize_reason(raw)
        if not norm:
            return
        key = norm.lower().replace("ё", "е")
        item = reason_counts.setdefault(key, {"reason": norm, "count": 0, "kinds": []})
        item["count"] += 1
        if kind not in item["kinds"]:
            item["kinds"].append(kind)

    for a in attempts:
        if a["decision"] == "rejected":
            _add_reason(a["comment"], "rejected_attempt")
    for t in tasks:
        if t["status"] == "declined":
            reason = (t["out_of_scope_warning"] or "").strip() or (t["review_hint"] or "").strip()
            _add_reason(reason or "Задача отклонена без указания причины", "declined_task")
    top_reasons = sorted(reason_counts.values(), key=lambda x: (-x["count"], x["reason"].lower()))[:10]

    stopped = 0
    stopped_ids: List[int] = []
    for t in tasks:
        if t["status"] in ("draft", "confirmed") and _stats_json_list(t["unresolved_critical_questions_json"]):
            stopped += 1
            stopped_ids.append(t["id"])

    return {
        "accepted_first_try_count": first_try,
        "accepted_first_try_percent": first_try_pct,
        "avg_attempts_all": avg_attempts_all,
        "tasks_with_attempts": len(with_attempts),
        "top_rejection_reasons": top_reasons,
        "stopped_on_clarification_count": stopped,
        "stopped_on_clarification_task_ids": stopped_ids,
    }


def _parse_user_settings(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def create_user(email: str, name: str, password_hash: str) -> Optional[Dict[str, Any]]:
    norm_email = email.strip().lower()
    clean_name = name.strip()
    ts = utc_now_str()
    conn = get_conn()
    try:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (norm_email,)).fetchone()
        if existing:
            return None
        with conn:
            user_id = conn.insert_returning_id(
                """
                INSERT INTO users (email, name, password_hash, avatar_data, settings_json, created_at)
                VALUES (?, ?, ?, '', '{}', ?)
                """,
                (norm_email, clean_name, password_hash, ts),
            )
        return {
            "id": user_id,
            "email": norm_email,
            "name": clean_name,
            "avatar_data": "",
            "settings": {},
            "created_at": ts,
        }
    except Exception as exc:
        msg = str(exc).lower()
        if "unique" in msg or "duplicate" in msg:
            return None
        raise
    finally:
        conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    norm_email = email.strip().lower()
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, email, name, password_hash, avatar_data, settings_json, created_at FROM users WHERE email = ?",
            (norm_email,),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "name": row["name"],
            "password_hash": row["password_hash"],
            "avatar_data": row["avatar_data"] or "",
            "settings": _parse_user_settings(row["settings_json"]),
            "created_at": row["created_at"],
        }
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT id, email, name, password_hash, avatar_data, settings_json, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "name": row["name"],
            "password_hash": row["password_hash"],
            "avatar_data": row["avatar_data"] or "",
            "settings": _parse_user_settings(row["settings_json"]),
            "created_at": row["created_at"],
        }
    finally:
        conn.close()


def update_user_profile(
    user_id: int,
    name: Optional[str] = None,
    password_hash: Optional[str] = None,
    avatar_data: Optional[str] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    sets = []
    vals: List[Any] = []
    if name is not None:
        sets.append("name = ?")
        vals.append(name.strip())
    if password_hash is not None:
        sets.append("password_hash = ?")
        vals.append(password_hash)
    if avatar_data is not None:
        sets.append("avatar_data = ?")
        vals.append(avatar_data)
    if settings is not None:
        sets.append("settings_json = ?")
        vals.append(json.dumps(settings, ensure_ascii=False))
    if sets:
        vals.append(user_id)
        conn = get_conn()
        try:
            with conn:
                conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", vals)
        finally:
            conn.close()
    return get_user_by_id(user_id)


def create_session(user_id: int, token_hash: str, ttl_seconds: int = 7 * 24 * 60 * 60) -> Dict[str, Any]:
    now_ts = utc_now_str()
    exp_ts = utc_now_str(offset_seconds=ttl_seconds)
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_ts,))
            sess_id = conn.insert_returning_id(
                """
                INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token_hash, user_id, now_ts, exp_ts, now_ts),
            )
        return {
            "id": sess_id,
            "user_id": user_id,
            "created_at": now_ts,
            "expires_at": exp_ts,
            "last_seen_at": now_ts,
        }
    finally:
        conn.close()


def get_session_user(token_hash: str) -> Optional[Dict[str, Any]]:
    if not token_hash:
        return None
    now_ts = utc_now_str()
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT s.id AS session_id, s.expires_at,
                   u.id, u.email, u.name, u.avatar_data, u.settings_json, u.created_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if str(row["expires_at"]) <= now_ts:
            with conn:
                conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_ts,))
            return None
        with conn:
            conn.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE id = ?",
                (now_ts, row["session_id"]),
            )
        return {
            "id": row["id"],
            "email": row["email"],
            "name": row["name"],
            "avatar_data": row["avatar_data"] or "",
            "settings": _parse_user_settings(row["settings_json"]),
            "created_at": row["created_at"],
        }
    finally:
        conn.close()


def delete_session(token_hash: str) -> None:
    if not token_hash:
        return
    conn = get_conn()
    try:
        with conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
    finally:
        conn.close()


def delete_other_sessions(user_id: int, keep_token_hash: str) -> int:
    """Удаляет все сессии пользователя, кроме текущей."""
    conn = get_conn()
    try:
        with conn:
            if keep_token_hash:
                cur = conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                    (user_id, keep_token_hash),
                )
            else:
                cur = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def cleanup_expired_sessions() -> int:
    now_ts = utc_now_str()
    conn = get_conn()
    try:
        with conn:
            cur = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_ts,))
            return int(cur.rowcount or 0)
    finally:
        conn.close()


def get_constructor_draft(site_id: int, user_id: int, page_file: str = "index.html") -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT site_id, user_id, page_file, changes_json, generated_page_json, chat_history_json, updated_at
            FROM constructor_drafts
            WHERE site_id = ? AND user_id = ? AND page_file = ?
            """,
            (site_id, user_id, page_file),
        ).fetchone()
        if not row:
            return None
        try:
            changes = json.loads(row["changes_json"] or "[]")
        except Exception:
            changes = []
        try:
            gen_page = json.loads(row["generated_page_json"] or "null")
        except Exception:
            gen_page = None
        try:
            chat_hist = json.loads(row["chat_history_json"] or "[]")
        except Exception:
            chat_hist = []
        return {
            "site_id": row["site_id"],
            "user_id": row["user_id"],
            "page_file": row["page_file"],
            "changes": changes if isinstance(changes, list) else [],
            "generated_page": gen_page if isinstance(gen_page, dict) else None,
            "chat_history": chat_hist if isinstance(chat_hist, list) else [],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def save_constructor_draft(
    site_id: int,
    user_id: int,
    page_file: str,
    changes: List[Dict[str, Any]],
    generated_page: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ts = now_str()
    ch_list = changes if isinstance(changes, list) else []
    gp_val = generated_page if isinstance(generated_page, dict) else None
    hist_list = chat_history[-40:] if isinstance(chat_history, list) else None
    ch_json = json.dumps(ch_list, ensure_ascii=False)
    gp_json = json.dumps(gp_val, ensure_ascii=False)
    conn = get_conn()
    try:
        with conn:
            existing = conn.execute(
                "SELECT id, chat_history_json FROM constructor_drafts WHERE site_id = ? AND user_id = ? AND page_file = ?",
                (site_id, user_id, page_file),
            ).fetchone()
            if existing:
                if hist_list is None:
                    try:
                        hist_list = json.loads(existing["chat_history_json"] or "[]")
                    except Exception:
                        hist_list = []
                hist_json = json.dumps(hist_list if isinstance(hist_list, list) else [], ensure_ascii=False)
                conn.execute(
                    """
                    UPDATE constructor_drafts
                    SET changes_json = ?, generated_page_json = ?, chat_history_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (ch_json, gp_json, hist_json, ts, existing["id"]),
                )
            else:
                hist_list = hist_list if isinstance(hist_list, list) else []
                hist_json = json.dumps(hist_list, ensure_ascii=False)
                conn.execute(
                    """
                    INSERT INTO constructor_drafts (site_id, user_id, page_file, changes_json, generated_page_json, chat_history_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (site_id, user_id, page_file, ch_json, gp_json, hist_json, ts),
                )
        return {
            "site_id": site_id,
            "user_id": user_id,
            "page_file": page_file,
            "changes": ch_list,
            "generated_page": gp_val,
            "chat_history": hist_list if isinstance(hist_list, list) else [],
            "updated_at": ts,
        }
    finally:
        conn.close()


def delete_constructor_draft(site_id: int, user_id: int, page_file: str = "index.html") -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                "DELETE FROM constructor_drafts WHERE site_id = ? AND user_id = ? AND page_file = ?",
                (site_id, user_id, page_file),
            )
    finally:
        conn.close()
