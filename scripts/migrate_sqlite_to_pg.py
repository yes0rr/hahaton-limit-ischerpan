"""Перенос всех данных из SQLite (data/app.db) в PostgreSQL с сохранением id, идемпотентностью и сбросом sequence."""

import argparse
import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import DB_PATH, get_conn, get_database_url, init_db

ALL_TABLES_TRUNCATE = (
    "attempt_files, task_questions, constructor_drafts, archived_sites, "
    "site_audit_log, audit_log, attempts, tasks, sessions, sites, users"
)

SERIAL_TABLES = (
    "users",
    "sessions",
    "sites",
    "tasks",
    "task_questions",
    "attempts",
    "attempt_files",
    "audit_log",
    "site_audit_log",
    "constructor_drafts",
)


def _row_val(row: sqlite3.Row, key: str, default):
    return row[key] if key in row and row[key] is not None else default


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return bool(
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (name,),
        ).fetchone()
    )


def _fetch_all(conn: sqlite3.Connection, table: str, order_by: str = "id ASC"):
    if not _has_table(conn, table):
        return []
    return conn.execute(f"SELECT * FROM {table} ORDER BY {order_by}").fetchall()


def migrate(sqlite_path: Path, pg_url: str, truncate: bool = False) -> dict:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Файл SQLite не найден: {sqlite_path}")
    if not pg_url.startswith(("postgresql://", "postgres://")):
        raise ValueError(
            "Укажите корректный DATABASE_URL, начинающийся с postgresql://"
        )

    os.environ["DATABASE_URL"] = pg_url
    init_db()

    src = sqlite3.connect(str(sqlite_path))
    src.row_factory = sqlite3.Row

    dst = get_conn()
    try:
        with dst:
            if truncate:
                dst.execute(
                    f"TRUNCATE TABLE {ALL_TABLES_TRUNCATE} RESTART IDENTITY CASCADE"
                )

            users = _fetch_all(src, "users")
            for r in users:
                dst.execute(
                    """
                    INSERT INTO users (id, email, name, password_hash, avatar_data, settings_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        str(r["email"]).strip().lower(),
                        r["name"],
                        r["password_hash"],
                        _row_val(r, "avatar_data", ""),
                        _row_val(r, "settings_json", "{}"),
                        r["created_at"],
                    ),
                )

            sessions = _fetch_all(src, "sessions", order_by="id ASC")
            for r in sessions:
                dst.execute(
                    """
                    INSERT INTO sessions (id, token_hash, user_id, created_at, expires_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["token_hash"],
                        r["user_id"],
                        r["created_at"],
                        r["expires_at"],
                        _row_val(r, "last_seen_at", r["created_at"]),
                    ),
                )

            sites = _fetch_all(src, "sites")
            for r in sites:
                dst.execute(
                    """
                    INSERT INTO sites (id, slug, name, domain, description, is_primary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["slug"],
                        r["name"],
                        _row_val(r, "domain", ""),
                        _row_val(r, "description", ""),
                        _row_val(r, "is_primary", 0),
                        r["created_at"],
                    ),
                )

            archived_sites = _fetch_all(src, "archived_sites", order_by="site_id ASC")
            for r in archived_sites:
                dst.execute(
                    """
                    INSERT INTO archived_sites (site_id, archived_by, archived_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT (site_id) DO NOTHING
                    """,
                    (
                        r["site_id"],
                        _row_val(r, "archived_by", None),
                        _row_val(r, "archived_at", ""),
                    ),
                )

            tasks = _fetch_all(src, "tasks")
            for r in tasks:
                dst.execute(
                    """
                    INSERT INTO tasks (
                        id, site_id, in_chat, source_message_id, source_message, clarity, review_hint,
                        title, page, files_json, change_desc, expected_result, acceptance_checks_json,
                        questions_json, unresolved_critical_questions_json, status, human_confirmed,
                        out_of_scope_warning, accepted_commit_hash, before_snapshot_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        _row_val(r, "site_id", 1),
                        _row_val(r, "in_chat", 0),
                        _row_val(r, "source_message_id", ""),
                        r["source_message"],
                        _row_val(r, "clarity", "новое"),
                        _row_val(r, "review_hint", ""),
                        _row_val(r, "title", ""),
                        _row_val(r, "page", ""),
                        _row_val(r, "files_json", "[]"),
                        _row_val(r, "change_desc", ""),
                        _row_val(r, "expected_result", ""),
                        _row_val(r, "acceptance_checks_json", "[]"),
                        _row_val(r, "questions_json", "[]"),
                        _row_val(r, "unresolved_critical_questions_json", "[]"),
                        _row_val(r, "status", "draft"),
                        _row_val(r, "human_confirmed", 0),
                        _row_val(r, "out_of_scope_warning", ""),
                        _row_val(r, "accepted_commit_hash", ""),
                        _row_val(r, "before_snapshot_json", "{}"),
                        r["created_at"],
                        r["updated_at"],
                    ),
                )

            task_questions = _fetch_all(src, "task_questions")
            for r in task_questions:
                dst.execute(
                    """
                    INSERT INTO task_questions (
                        id, task_id, idx, question, is_critical, answer, answered_by, created_at, answered_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["task_id"],
                        _row_val(r, "idx", 0),
                        r["question"],
                        _row_val(r, "is_critical", 1),
                        _row_val(r, "answer", ""),
                        _row_val(r, "answered_by", None),
                        r["created_at"],
                        _row_val(r, "answered_at", ""),
                    ),
                )

            attempts = _fetch_all(src, "attempts")
            for r in attempts:
                dst.execute(
                    """
                    INSERT INTO attempts (
                        id, task_id, number, mode, model_name, summary,
                        changed_files_json, out_of_scope_files_json, proposed_files_json,
                        diff_text, diff_files_json, auto_checks_json, reviewer_notes_json,
                        decision, comment, created_at, decided_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["task_id"],
                        r["number"],
                        _row_val(r, "mode", "demo"),
                        _row_val(r, "model_name", "Demo-Agent"),
                        _row_val(r, "summary", ""),
                        _row_val(r, "changed_files_json", "[]"),
                        _row_val(r, "out_of_scope_files_json", "[]"),
                        _row_val(r, "proposed_files_json", "{}"),
                        _row_val(r, "diff_text", ""),
                        _row_val(r, "diff_files_json", "[]"),
                        _row_val(r, "auto_checks_json", "[]"),
                        _row_val(r, "reviewer_notes_json", "[]"),
                        _row_val(r, "decision", "pending"),
                        _row_val(r, "comment", ""),
                        r["created_at"],
                        _row_val(r, "decided_at", ""),
                    ),
                )

            attempt_files = _fetch_all(src, "attempt_files")
            for r in attempt_files:
                dst.execute(
                    """
                    INSERT INTO attempt_files (
                        id, attempt_id, path, content_before, content_after, applied_at, rolled_back_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["attempt_id"],
                        r["path"],
                        _row_val(r, "content_before", ""),
                        _row_val(r, "content_after", ""),
                        _row_val(r, "applied_at", ""),
                        _row_val(r, "rolled_back_at", ""),
                    ),
                )

            audit_logs = _fetch_all(src, "audit_log")
            for r in audit_logs:
                dst.execute(
                    """
                    INSERT INTO audit_log (id, task_id, user_id, event_type, actor, message, details_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        r["task_id"],
                        _row_val(r, "user_id", None),
                        r["event_type"],
                        r["actor"],
                        r["message"],
                        _row_val(r, "details_json", "{}"),
                        r["created_at"],
                    ),
                )

            site_audit_logs = _fetch_all(src, "site_audit_log")
            for r in site_audit_logs:
                dst.execute(
                    """
                    INSERT INTO site_audit_log (
                        id, site_id, task_id, user_id, event_type, actor, message, details_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        _row_val(r, "site_id", 1),
                        _row_val(r, "task_id", None),
                        _row_val(r, "user_id", None),
                        r["event_type"],
                        r["actor"],
                        r["message"],
                        _row_val(r, "details_json", "{}"),
                        r["created_at"],
                    ),
                )

            constructor_drafts = _fetch_all(src, "constructor_drafts")
            for r in constructor_drafts:
                dst.execute(
                    """
                    INSERT INTO constructor_drafts (
                        id, site_id, user_id, page_file, changes_json, generated_page_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        r["id"],
                        _row_val(r, "site_id", 1),
                        r["user_id"],
                        _row_val(r, "page_file", "index.html"),
                        _row_val(r, "changes_json", "[]"),
                        _row_val(r, "generated_page_json", "null"),
                        r["updated_at"],
                    ),
                )

            # Сброс sequence для всех таблиц, чтобы новые INSERT не конфликтовали по id
            for table in SERIAL_TABLES:
                dst.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {table}), 1),
                        (SELECT COUNT(*) > 0 FROM {table})
                    )
                    """
                )

            counts = {
                "users": len(users),
                "sessions": len(sessions),
                "sites": len(sites),
                "archived_sites": len(archived_sites),
                "tasks": len(tasks),
                "task_questions": len(task_questions),
                "attempts": len(attempts),
                "attempt_files": len(attempt_files),
                "audit_log": len(audit_logs),
                "site_audit_log": len(site_audit_logs),
                "constructor_drafts": len(constructor_drafts),
            }
            return counts
    finally:
        src.close()
        dst.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Перенос данных из SQLite (data/app.db) в PostgreSQL"
    )
    parser.add_argument(
        "--sqlite",
        default=str(DB_PATH),
        help="Путь к файлу SQLite (по умолчанию data/app.db)",
    )
    parser.add_argument(
        "--pg",
        default="",
        help="Строка подключения PostgreSQL (по умолчанию DATABASE_URL из окружения или .env)",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Очистить таблицы PostgreSQL перед переносом",
    )
    args = parser.parse_args()

    pg_url = args.pg.strip() or get_database_url()
    counts = migrate(Path(args.sqlite), pg_url, truncate=args.truncate)
    summary = ", ".join(f"{k}={v}" for k, v in counts.items())
    print(f"Готово. Перенесено: {summary}.")


if __name__ == "__main__":
    main()
