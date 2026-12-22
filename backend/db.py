import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from .sandbox import DATA_DIR, PRIMARY_SITE_SLUG, get_site_allowed_files, sanitize_slug

DB_PATH = DATA_DIR / "app.db"
MESSAGES_PATH = DATA_DIR / "messages.json"


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        with conn:
            conn.executescript(
                """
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
                    site_id INTEGER DEFAULT 1,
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
                    status TEXT DEFAULT 'draft',
                    human_confirmed INTEGER DEFAULT 0,
                    out_of_scope_warning TEXT DEFAULT '',
                    accepted_commit_hash TEXT DEFAULT '',
                    before_snapshot_json TEXT DEFAULT '{}',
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
                    proposed_files_json TEXT DEFAULT '{}',
                    diff_text TEXT DEFAULT '',
                    diff_files_json TEXT DEFAULT '[]',
                    auto_checks_json TEXT DEFAULT '[]',
                    reviewer_notes_json TEXT DEFAULT '[]',
                    decision TEXT DEFAULT 'pending',
                    comment TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    decided_at TEXT DEFAULT '',
                    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    message TEXT NOT NULL,
                    details_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );
                """
            )
            # Мягкая миграция, если БД была создана ранее без site_id / in_chat
            cols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()}
            if "site_id" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN site_id INTEGER DEFAULT 1")
            if "in_chat" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN in_chat INTEGER DEFAULT 0")
                # Всё, что уже трогали или пользовательское — сразу показываем в чате
                conn.execute(
                    """
                    UPDATE tasks SET in_chat = 1
                    WHERE title != '' OR status != 'draft' OR source_message_id NOT LIKE 'T%'
                    """
                )
    finally:
        conn.close()


def seed_preset_messages() -> None:
    init_db()
    conn = get_conn()
    try:
        with conn:
            ts = now_str()
            # 1. Основной учебный сайт
            site_row = conn.execute("SELECT id FROM sites WHERE slug = ?", (PRIMARY_SITE_SLUG,)).fetchone()
            if not site_row:
                cur = conn.execute(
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
                primary_id = cur.lastrowid
            else:
                primary_id = site_row["id"]

            # 2. Учебные сообщения T1-T8 (лежат во входящих сайта «Открытый город», T1 сразу открываем в чате если чат пуст)
            count = conn.execute("SELECT COUNT(*) FROM tasks WHERE site_id = ?", (primary_id,)).fetchone()[0]
            if count == 0 and MESSAGES_PATH.exists():
                messages = json.loads(MESSAGES_PATH.read_text(encoding="utf-8"))
                for m in messages:
                    cur = conn.execute(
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
                    task_id = cur.lastrowid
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


def reset_db() -> None:
    init_db()
    conn = get_conn()
    try:
        with conn:
            conn.executescript(
                """
                DELETE FROM audit_log;
                DELETE FROM attempts;
                DELETE FROM tasks;
                DELETE FROM sites;
                DELETE FROM sqlite_sequence;
                """
            )
    finally:
        conn.close()
    seed_preset_messages()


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


def create_site(name: str, domain: str = "", description: str = "") -> Dict[str, Any]:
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
            cur = conn.execute(
                """
                INSERT INTO sites (slug, name, domain, description, is_primary, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (slug, name.strip(), dom, description.strip() or "Подключённый клиентский сайт", ts),
            )
            site_id = cur.lastrowid
        return get_site(site_id)
    finally:
        conn.close()


def add_audit(task_id: int, event_type: str, actor: str, message: str, details: Optional[dict] = None) -> None:
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO audit_log (task_id, event_type, actor, message, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    event_type,
                    actor,
                    message,
                    json.dumps(details or {}, ensure_ascii=False),
                    now_str(),
                ),
            )
    finally:
        conn.close()


def _row_to_task(row: sqlite3.Row, site_slug: str = PRIMARY_SITE_SLUG) -> Dict[str, Any]:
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


def _row_to_attempt(row: sqlite3.Row, site_slug: str = PRIMARY_SITE_SLUG) -> Dict[str, Any]:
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


def list_tasks(site_id: Optional[int] = None, include_details: bool = False) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        slug_map = {r["id"]: r["slug"] for r in conn.execute("SELECT id, slug FROM sites").fetchall()}
        if site_id is not None:
            rows = conn.execute("SELECT * FROM tasks WHERE site_id = ? ORDER BY id ASC", (site_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tasks ORDER BY id ASC").fetchall()
        tasks = []
        for r in rows:
            slug = slug_map.get(r["site_id"] or 1, PRIMARY_SITE_SLUG)
            t = _row_to_task(r, slug)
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
                att_count = conn.execute("SELECT COUNT(*) FROM attempts WHERE task_id = ?", (t["id"],)).fetchone()[0]
                t["attempts_count"] = att_count
            tasks.append(t)
        return tasks
    finally:
        conn.close()


def get_task_detail(task_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        srow = conn.execute("SELECT slug FROM sites WHERE id = ?", (row["site_id"] or 1,)).fetchone()
        slug = srow["slug"] if srow else PRIMARY_SITE_SLUG
        task = _row_to_task(row, slug)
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


def get_attempt_proposed_files(task_id: int, attempt_num: int) -> Optional[Dict[str, str]]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT proposed_files_json FROM attempts WHERE task_id = ? AND number = ?",
            (task_id, attempt_num),
        ).fetchone()
        if not row:
            return None
        return json.loads(row["proposed_files_json"] or "{}")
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


def create_custom_task(message: str, site_id: int = 1) -> int:
    ts = now_str()
    conn = get_conn()
    try:
        with conn:
            count = conn.execute("SELECT COUNT(*) FROM tasks WHERE site_id = ?", (site_id,)).fetchone()[0]
            msg_id = f"C{count + 1}"
            cur = conn.execute(
                """
                INSERT INTO tasks (
                    site_id, in_chat, source_message_id, source_message, clarity, status, created_at, updated_at
                ) VALUES (?, 1, ?, ?, 'запрос в чате', 'draft', ?, ?)
                """,
                (site_id, msg_id, message.strip(), ts, ts),
            )
            task_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO audit_log (task_id, event_type, actor, message, details_json, created_at)
                VALUES (?, 'message_received', 'Заказчик', ?, '{}', ?)
                """,
                (task_id, f"Новое сообщение {msg_id}: «{message.strip()}»", ts),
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
) -> int:
    conn = get_conn()
    try:
        with conn:
            last_num = conn.execute(
                "SELECT COALESCE(MAX(number), 0) FROM attempts WHERE task_id = ?", (task_id,)
            ).fetchone()[0]
            num = last_num + 1
            conn.execute(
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


def compute_stats(site_id: Optional[int] = None) -> Dict[str, Any]:
    conn = get_conn()
    try:
        if site_id is not None:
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

    att_by_task: Dict[int, List[sqlite3.Row]] = {}
    for a in attempts:
        att_by_task.setdefault(a["task_id"], []).append(a)

    accepted_first_try = 0
    attempts_for_done = []
    for t in accepted_tasks + rolled_back_tasks:
        t_atts = att_by_task.get(t["id"], [])
        if t_atts:
            attempts_for_done.append(len(t_atts))
            if len(t_atts) == 1:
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
    }
