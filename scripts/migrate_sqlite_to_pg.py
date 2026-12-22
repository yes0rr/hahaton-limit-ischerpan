#!/usr/bin/env python3
"""Перенос данных из SQLite (data/app.db) в PostgreSQL с сохранением id и сбросом sequence."""

import argparse
import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import DB_PATH, get_conn, get_database_url, init_db  # noqa: E402


def _row_val(row: sqlite3.Row, key: str, default):
    return row[key] if key in row.keys() and row[key] is not None else default


def migrate(sqlite_path: Path, pg_url: str, truncate: bool = False) -> dict:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Файл SQLite не найден: {sqlite_path}")
    if not (pg_url.startswith("postgresql://") or pg_url.startswith("postgres://")):
        raise ValueError("Укажите корректный DATABASE_URL, начинающийся с postgresql://")

    os.environ["DATABASE_URL"] = pg_url
    init_db()

    src = sqlite3.connect(str(sqlite_path))
    src.row_factory = sqlite3.Row

    dst = get_conn()
    try:
        with dst:
            existing_users = dst.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            existing_sites = dst.execute("SELECT COUNT(*) FROM sites").fetchone()[0]
            existing_tasks = dst.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            if (existing_users > 0 or existing_sites > 0 or existing_tasks > 0) and not truncate:
                raise RuntimeError(
                    "В базе PostgreSQL уже есть данные. "
                    "Запустите скрипт с флагом --truncate, чтобы очистить её перед переносом."
                )

            if truncate:
                dst.execute("TRUNCATE TABLE sessions, audit_log, attempts, tasks, sites, users RESTART IDENTITY CASCADE")

            has_users_tbl = src.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'"
            ).fetchone()
            users = src.execute("SELECT * FROM users ORDER BY id ASC").fetchall() if has_users_tbl else []
            for r in users:
                dst.execute(
                    """
                    INSERT INTO users (id, email, name, password_hash, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        r["id"],
                        str(r["email"]).strip().lower(),
                        r["name"],
                        r["password_hash"],
                        r["created_at"],
                    ),
                )

            sites = src.execute("SELECT * FROM sites ORDER BY id ASC").fetchall()
            for r in sites:
                dst.execute(
                    """
                    INSERT INTO sites (id, slug, name, domain, description, is_primary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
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

            tasks = src.execute("SELECT * FROM tasks ORDER BY id ASC").fetchall()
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

            attempts = src.execute("SELECT * FROM attempts ORDER BY id ASC").fetchall()
            for r in attempts:
                dst.execute(
                    """
                    INSERT INTO attempts (
                        id, task_id, number, mode, model_name, summary,
                        changed_files_json, out_of_scope_files_json, proposed_files_json,
                        diff_text, diff_files_json, auto_checks_json, reviewer_notes_json,
                        decision, comment, created_at, decided_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

            audit_logs = src.execute("SELECT * FROM audit_log ORDER BY id ASC").fetchall()
            for r in audit_logs:
                dst.execute(
                    """
                    INSERT INTO audit_log (id, task_id, user_id, event_type, actor, message, details_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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

            # Сброс sequence для всех таблиц, чтобы новые INSERT не конфликтовали по id
            for table in ("users", "sites", "tasks", "attempts", "audit_log"):
                dst.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table}', 'id'),
                        COALESCE((SELECT MAX(id) FROM {table}), 1),
                        (SELECT COUNT(*) > 0 FROM {table})
                    )
                    """
                )

            return {
                "users": len(users),
                "sites": len(sites),
                "tasks": len(tasks),
                "attempts": len(attempts),
                "audit_log": len(audit_logs),
            }
    finally:
        src.close()
        dst.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Перенос данных из SQLite (data/app.db) в PostgreSQL")
    parser.add_argument("--sqlite", default=str(DB_PATH), help="Путь к файлу SQLite (по умолчанию data/app.db)")
    parser.add_argument("--pg", default="", help="Строка подключения PostgreSQL (по умолчанию DATABASE_URL из окружения или .env)")
    parser.add_argument("--truncate", action="store_true", help="Очистить таблицы PostgreSQL перед переносом")
    args = parser.parse_args()

    pg_url = args.pg.strip() or get_database_url()
    counts = migrate(Path(args.sqlite), pg_url, truncate=args.truncate)
    print(
        f"Готово. Перенесено: users={counts['users']}, sites={counts['sites']}, "
        f"tasks={counts['tasks']}, attempts={counts['attempts']}, audit_log={counts['audit_log']}."
    )


if __name__ == "__main__":
    main()
