import hashlib
import json
import mimetypes
from datetime import datetime
import os
import re
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from email.parser import BytesParser
from email.policy import default as email_default_policy
from urllib.parse import parse_qs, unquote, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.auth import (
    SESSION_TTL_SECONDS,
    build_clear_session_cookie,
    build_session_cookie,
    check_login_rate_limit,
    check_password_change_rate_limit,
    check_register_rate_limit,
    clear_login_failures,
    clear_password_change_failures,
    generate_session_token,
    hash_password,
    hash_session_token,
    normalize_email,
    parse_session_cookie,
    record_login_failure,
    record_password_change_failure,
    record_register_attempt,
    validate_email,
    validate_name,
    validate_password,
    verify_password,
)
from backend.checks import autofix_site_files, evaluate_handover_gate, run_auto_checks
from backend.speech import (
    MAX_AUDIO_BYTES,
    VoiceBadAudioError,
    VoiceTooLargeError,
    VoiceUnavailableError,
    get_voice_status,
    preload_model_async,
    transcribe_audio,
)
from backend.constructor_ai import (
    generate_hints,
    get_constructor_ai_status,
    handle_constructor_chat,
)
from backend.db import (
    VALID_TASK_STATUSES,
    add_audit,
    add_site_audit,
    archive_site,
    PRIMARY_SITE_PROTECTED_MESSAGE,
    PRIMARY_SITE_METADATA_PROTECTED_MESSAGE,
    is_primary_site_record,
    list_archived_site_ids,
    mark_attempt_files_applied,
    mark_task_attempt_files_rolled_back,
    record_task_question_answers,
    compute_stats,
    create_custom_task,
    create_session,
    create_site,
    rename_site,
    update_site_domain,
    create_user,
    delete_constructor_draft,
    delete_other_sessions,
    delete_session,
    get_attempt,
    get_attempt_proposed_files,
    get_conn,
    get_constructor_draft,
    get_session_user,
    get_site,
    get_task_detail,
    get_task_rollback_data,
    get_user_by_email,
    get_user_by_id,
    insert_attempt,
    list_site_audit,
    list_sites,
    list_tasks,
    reset_db,
    save_constructor_draft,
    seed_preset_messages,
    update_attempt_decision,
    update_task_fields,
    update_user_profile,
)
from backend.uploads import UploadError, MAX_IMAGE_BYTES, save_site_image
from backend.git_ops import (
    GitOpError,
    commit_accepted_change,
    create_fork_branch,
    create_starter_site_files,
    ensure_workspace_initialized,
    get_git_log,
    get_version_tree,
    is_commit_ancestor,
    merge_fork_to_main,
    reset_demo_workspace,
    restore_commit_version,
    read_site_file_before_commit,
    rollback_task_change,
    switch_branch,
)
from backend.llm_service import (
    _parse_editor_response,
    build_editor_prompt,
    clarify_task,
    default_agent_mode,
    load_env_config,
    run_editor_agent,
    run_reviewer_agent,
)
from backend.ollama_agent import AgentError, endpoint as ollama_endpoint
from backend import ollama_queue
from backend.repository import RepositoryError, install_import, metadata as repository_metadata, prepare_import, publish, remove_import, replace_import, sync
from backend.site_advice import site_suggestions
from backend.sandbox import (
    ALLOWED_FILES,
    PRIMARY_SITE_SLUG,
    SITE_STAGING_DIR,
    SITE_WORKSPACE_DIR,
    SandboxViolation,
    get_site_allowed_files,
    get_site_workspace_dir,
    cleanup_staging_attempt,
    materialize_staging,
    read_workspace_files,
    safe_asset,
    validate_filename,
    is_safe_new_site_file,
)

FRONTEND_DIR = ROOT_DIR / "frontend"
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 МБ
MAX_AVATAR_LEN = 220_000  # ~160 КБ картинка в base64 data URL
_AVATAR_DATA_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+$")

# Единая таблица допустимых переходов статусов задач
ALLOWED_STATUS_TRANSITIONS = {
    "draft": {"draft", "confirmed", "declined"},
    "confirmed": {"draft", "confirmed", "in_progress", "declined"},
    "in_progress": {"confirmed", "rejected", "review"},
    "review": {"review", "accepted", "rejected", "declined"},
    "accepted": {"rolled_back"},
    "rejected": {"draft", "confirmed", "in_progress", "declined"},
    "rolled_back": set(),
    "declined": set(),
}

# Разрешённые поля для редактирования карточки задачи через PUT /api/tasks/:id
_PUT_EDITABLE_FIELDS = {
    "in_chat",
    "title",
    "page",
    "files",
    "change",
    "expected_result",
    "acceptance_checks",
    "questions",
    "unresolved_critical_questions",
    "human_confirmed",
    "out_of_scope_warning",
    "status",
}

# Короткий кэш git-лога и дерева версий
_GIT_CACHE: dict = {}
_GIT_CACHE_TTL = 4.0

# Состояние фоновых запусков агента: {task_id: {status, stage, error, started_at, finished_at, mode}}
_AGENT_JOBS: dict = {}
_AGENT_CANCEL_EVENTS: dict = {}
_AGENT_ACTIVE_RUNS: set[int] = set()
_AGENT_JOBS_LOCK = threading.Lock()
_TASK_ACTION_LOCKS = tuple(threading.Lock() for _ in range(64))

# Кеш идей Qwen по site_id и хешу файлов/истории правок
_SUGGESTIONS_CACHE: dict = {}
_SUGGESTIONS_CACHE_LOCK = threading.Lock()


def _suggestions_fingerprint(tasks: list, files: dict) -> str:
    h = hashlib.sha256()
    for name in sorted(files.keys()):
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        h.update(str(files[name]).encode("utf-8"))
        h.update(b"\0")
    for t in sorted(tasks, key=lambda x: x.get("id", 0)):
        if t.get("in_chat") and t.get("status") in ("accepted", "rejected", "rolled_back"):
            h.update(f"{t.get('id')}:{t.get('status')}:{t.get('accepted_commit_hash') or ''};".encode("utf-8"))
    return h.hexdigest()[:16]


def _reset_cancel_event(task_id: int) -> threading.Event:
    ev = threading.Event()
    with _AGENT_JOBS_LOCK:
        _AGENT_CANCEL_EVENTS[task_id] = ev
    return ev


def _is_agent_cancelled(task_id: int, cancel_ev: threading.Event | None = None) -> bool:
    if cancel_ev is not None and cancel_ev.is_set():
        return True
    with _AGENT_JOBS_LOCK:
        ev = _AGENT_CANCEL_EVENTS.get(task_id)
        return bool(ev and ev.is_set())


def _cancel_agent_job(task_id: int) -> int | None:
    with _AGENT_JOBS_LOCK:
        ev = _AGENT_CANCEL_EVENTS.get(task_id)
        if ev is not None:
            ev.set()
        else:
            ev = threading.Event()
            ev.set()
            _AGENT_CANCEL_EVENTS[task_id] = ev
        job = _AGENT_JOBS.get(task_id)
        return job.get("attempt_num") if isinstance(job, dict) else None


def _get_git_cached(slug: str):
    now = time.monotonic()
    hit = _GIT_CACHE.get(slug)
    if hit and (now - hit["ts"]) < _GIT_CACHE_TTL:
        return hit["log"], hit["tree"]
    glog = get_git_log(site_slug=slug)
    vtree = get_version_tree(site_slug=slug)
    _GIT_CACHE[slug] = {"ts": now, "log": glog, "tree": vtree}
    return glog, vtree


def _invalidate_git_cache(slug: str = None):
    if slug:
        _GIT_CACHE.pop(slug, None)
    else:
        _GIT_CACHE.clear()


class _HttpError(Exception):
    def __init__(self, message: str, status: int = 400, extra: dict = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.extra = extra or {}



def _card_snapshot(task: dict) -> dict:
    return {
        "title": str(task.get("title") or ""),
        "page": str(task.get("page") or ""),
        "change": str(task.get("change") or ""),
        "expected_result": str(task.get("expected_result") or ""),
        "acceptance_checks": [str(x).strip() for x in (task.get("acceptance_checks") or []) if str(x).strip()],
        "open_questions": [str(x).strip() for x in (task.get("unresolved_critical_questions") or []) if str(x).strip()],
        "human_confirmed": bool(task.get("human_confirmed")),
        "status": str(task.get("status") or ""),
        "source_message": str(task.get("source_message") or ""),
    }

def _ensure_transition(current_status: str, target_status: str) -> None:
    if target_status not in VALID_TASK_STATUSES:
        raise _HttpError(f"Недопустимый статус задачи: «{target_status}».", 400)
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise _HttpError(
            f"Недопустимый переход статуса задачи: из «{current_status}» в «{target_status}».",
            409,
        )


def _parse_site_id(raw, default: int = 1) -> int:
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise _HttpError("Некорректный идентификатор сайта (site_id).", 400)
    try:
        val = int(raw)
    except (ValueError, TypeError):
        raise _HttpError("Некорректный идентификатор сайта (site_id): ожидается положительное число.", 400)
    if val <= 0:
        raise _HttpError("Некорректный идентификатор сайта (site_id): ожидается положительное число.", 400)
    return val


def _get_agent_job(task_id: int):
    with _AGENT_JOBS_LOCK:
        job = _AGENT_JOBS.get(task_id)
        return dict(job) if job else None


def _set_agent_job(task_id: int, **kwargs):
    with _AGENT_JOBS_LOCK:
        cur = _AGENT_JOBS.get(task_id, {})
        cur.update(kwargs)
        _AGENT_JOBS[task_id] = cur


_QUEUE_CLEARED = {"queued": False, "queue_position": 0, "queue_size": 0}


def _set_agent_queue_state(task_id: int, info: dict):
    """Сохраняет структурированное состояние очереди к ИИ в agent_job задачи.

    Обновляет только ещё работающую задачу, чтобы запоздалое уведомление очереди
    не перезаписало уже остановленную или завершённую задачу.
    """
    with _AGENT_JOBS_LOCK:
        cur = _AGENT_JOBS.get(task_id)
        if not isinstance(cur, dict) or cur.get("status") != "running":
            return
        queued = bool(info.get("queued"))
        cur["queued"] = queued
        cur["queue_position"] = int(info.get("queue_position") or 0) if queued else 0
        cur["queue_size"] = int(info.get("queue_size") or 0) if queued else 0
        cur["max_concurrent"] = int(info.get("max_concurrent") or ollama_queue.max_concurrent())
        if queued:
            cur["stage"] = ollama_queue.queued_stage_text(cur["queue_position"], cur["queue_size"])
        _AGENT_JOBS[task_id] = cur


def _save_attempt_to_db(
    task: dict, mode: str, model_name: str, summary: str,
    proposed_files: dict, body: dict, model_input=None, cancel_ev: threading.Event | None = None,
    started_at: float | None = None,
) -> dict:
    task_id = task["id"]
    slug = task.get("site_slug", PRIMARY_SITE_SLUG)
    next_num = len(task["attempts"]) + 1
    ws_files = read_workspace_files(site_slug=slug)
    if model_input is not None and any(
        ws_files.get(name) != model_input.get(name) for name in proposed_files
    ):
        raise AgentError("Рабочий сайт изменился во время подготовки правки. Запустите агента ещё раз.")
    # Однозначно пропущенная запятая между элементами JS-массива/объекта ('}' перед '{') исправляется точечно.
    proposed_files, _ = autofix_site_files(proposed_files)
    staged = materialize_staging(
        task_id, next_num, proposed_files, task.get("files") or [], site_slug=slug
    )
    if not staged["changed_files"] or not staged["diff_text"].strip():
        cleanup_staging_attempt(task_id, next_num)
        raise AgentError(
            "Агент не внёс изменений в файлы сайта. Уточните задачу или опишите конкретнее, что нужно поменять."
        )

    auto_checks = run_auto_checks(
        task=task,
        base_files=ws_files,
        proposed_files=staged["validated_files"],
        changed_files=staged["changed_files"],
        out_of_scope_files=staged["out_of_scope_files"],
    )
    reviewer_notes = run_reviewer_agent(
        task=task,
        diff_text=staged["diff_text"],
        changed_files=staged["changed_files"],
        out_of_scope_files=staged["out_of_scope_files"],
        mode=mode,
        api_override=body.get("api_config"),
        skip_llm=str(model_name or "").startswith("Правила"),
    )

    with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
        if cancel_ev is not None and cancel_ev.is_set():
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        att_num = insert_attempt(
            task_id=task_id,
            mode=mode,
            model_name=model_name,
            summary=summary,
            changed_files=staged["changed_files"],
            out_of_scope_files=staged["out_of_scope_files"],
            proposed_files=staged["validated_files"],
            diff_text=staged["diff_text"],
            diff_files=staged["diff_files"],
            auto_checks=auto_checks,
            reviewer_notes=reviewer_notes,
            base_files=ws_files,
        )
        update_task_fields(task_id, {"status": "review", "in_chat": True})
        add_audit(
            task_id,
            "attempt_ready",
            f"Агент ({model_name})",
            f"Попытка #{att_num} готова к проверке: {summary}",
            {
                "changed_files": staged["changed_files"],
                "out_of_scope_files": staged["out_of_scope_files"],
                "attempt": att_num,
                **({"response_ms": round((time.monotonic() - started_at) * 1000)} if started_at is not None else {}),
                "base_hashes": {name: _file_digest(ws_files.get(name)) for name in staged["changed_files"]},
            },
        )
        updated = get_task_detail(task_id)
        updated["gate"] = evaluate_handover_gate(updated)
        return updated


def _reserve_editor_run(task: dict, mode: str, actor: str, uid: int):
    task_id = task["id"]
    next_num = len(task["attempts"]) + 1
    if task_id in _AGENT_ACTIVE_RUNS:
        raise _HttpError("Предыдущий запуск ещё останавливается. Повторите через несколько секунд.", 409)
    _ensure_transition(task["status"], "in_progress")
    cancel_ev = _reset_cancel_event(task_id)
    _set_agent_job(
        task_id,
        status="running",
        stage="Агент готовит правку в песочнице...",
        error="",
        reason="",
        mode=mode,
        attempt_num=next_num,
        started_at=time.time(),
        finished_at=None,
        queued=False,
        queue_position=0,
        queue_size=0,
        max_concurrent=ollama_queue.max_concurrent(),
    )
    update_task_fields(task_id, {"status": "in_progress", "in_chat": True})
    add_audit(task_id, "agent_started", f"{actor} → Агент", f"Запущена попытка #{next_num} (режим: {mode}).", user_id=uid)
    _AGENT_ACTIVE_RUNS.add(task_id)
    return cancel_ev


def _execute_agent_job(
    task: dict,
    prev_status: str,
    mode: str,
    simulate_error: bool,
    rejection_comment: str,
    body: dict,
    actor: str,
    uid: int,
    cancel_ev: threading.Event,
) -> dict:
    started_at = time.monotonic()
    task_id = task["id"]
    slug = task.get("site_slug", PRIMARY_SITE_SLUG)
    next_num = len(task["attempts"]) + 1
    try:
        if _is_agent_cancelled(task_id, cancel_ev):
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        ws_files = read_workspace_files(site_slug=slug)
        ollama_queue.bind_job(
            cancel_check=lambda: _is_agent_cancelled(task_id, cancel_ev),
            on_stage=lambda stage: _set_agent_job(task_id, stage=stage),
            refresh_files=lambda: read_workspace_files(site_slug=slug),
            on_queue=lambda info: _set_agent_queue_state(task_id, info),
        )
        try:
            agent_res = run_editor_agent(
                task=task,
                workspace_files=ws_files,
                mode=mode,
                attempt_number=next_num,
                rejection_comment=rejection_comment,
                simulate_error=simulate_error,
                api_override=body.get("api_config"),
                background=bool(body.get("async")),
            )
        finally:
            fresh_after_queue = ollama_queue.refreshed_files()
            ollama_queue.unbind_job()
        if isinstance(fresh_after_queue, dict):
            # Задача ждала в очереди к Ollama: модель работала по файлам, перечитанным после получения слота.
            ws_files = fresh_after_queue
        if _is_agent_cancelled(task_id, cancel_ev):
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        _set_agent_job(task_id, stage="Проверяю изменения в песочнице...")
        updated = _save_attempt_to_db(
            task,
            mode,
            agent_res["model_name"],
            agent_res["summary"],
            agent_res["files"],
            body,
            model_input=ws_files,
            cancel_ev=cancel_ev,
            started_at=started_at,
        )
        if _is_agent_cancelled(task_id, cancel_ev):
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        _set_agent_job(
            task_id,
            status="done",
            stage="Готово к проверке",
            error="",
            finished_at=time.time(),
        )
        return updated
    except AgentError as e:
        if _is_agent_cancelled(task_id, cancel_ev):
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        err_msg = str(e)
        update_task_fields(task_id, {"status": prev_status})
        add_audit(task_id, "agent_failed", "Агент", err_msg, user_id=uid)
        _set_agent_job(task_id, status="error", stage="Ошибка агента", error=err_msg, finished_at=time.time())
        raise _HttpError(err_msg, 422)
    except SandboxViolation as e:
        err_msg = f"Блокировка песочницы: {e}"
        update_task_fields(task_id, {"status": prev_status})
        add_audit(task_id, "agent_error", "Агент", err_msg, user_id=uid)
        _set_agent_job(task_id, status="error", stage="Ошибка песочницы", error=err_msg, finished_at=time.time())
        raise _HttpError(err_msg, 400)
    except Exception as e:
        if _is_agent_cancelled(task_id, cancel_ev):
            cleanup_staging_attempt(task_id, next_num)
            return get_task_detail(task_id)
        raw_err = str(e) or "Не удалось выполнить задачу агентом."
        low_err = raw_err.lower()
        is_timeout = ("timeout" in low_err) or ("timed out" in low_err) or ("таймаут" in low_err)
        err_msg = (
            "Агент не успел ответить за отведённое время (таймаут модели). Нажмите «Повторить»."
            if is_timeout
            else raw_err
        )
        update_task_fields(task_id, {"status": prev_status})
        add_audit(task_id, "agent_error", "Агент", f"Ошибка агента: {err_msg[:300]}", user_id=uid)
        _set_agent_job(
            task_id,
            status="error",
            stage="Таймаут модели" if is_timeout else "Ошибка агента",
            error=err_msg,
            reason="timeout" if is_timeout else "error",
            finished_at=time.time(),
        )
        raise _HttpError(err_msg, 504 if is_timeout else 502)
    finally:
        with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
            _AGENT_ACTIVE_RUNS.discard(task_id)


def _file_digest(content):
    return None if content is None else hashlib.sha256(content.encode("utf-8")).hexdigest()


def is_demo_user(user):
    email = str((user or {}).get("email") or "")
    return email == "demo@notamedia.invalid" or bool(re.fullmatch(r"demo-[a-f0-9]{16}@notamedia\.invalid", email))


def is_demo_study_site(site):
    return bool(site and re.fullmatch(r"open-city-[a-f0-9]{16}", site["slug"]))


def visible_sites(user_id=None):
    archived = list_archived_site_ids()
    user = get_user_by_id(user_id) if user_id else None
    is_demo = is_demo_user(user)
    conn = get_conn()
    try:
        owners = {int(row[0]): int(row[1]) for row in conn.execute("SELECT site_id, user_id FROM site_owners").fetchall()}
    finally:
        conn.close()
    result = []
    for site in list_sites():
        repo = repository_metadata(site["slug"])
        owner = owners.get(site["id"])
        if (site["id"] in archived or (repo and repo.get("owner_user_id") != user_id)
                or (owner is not None and owner != user_id)
                or (is_demo and owner is None and not repo)):
            continue
        if repo:
            site["repository"] = {key: repo[key] for key in ("url", "branch", "site_path")}
        result.append(site)
    return result


def require_site_access(user, site_id, allow_archived=False):
    site = get_site(site_id)
    if site:
        if not allow_archived and site["id"] in list_archived_site_ids():
            raise _HttpError("Сайт не найден.", 404)
        repo = repository_metadata(site["slug"])
        if repo and repo.get("owner_user_id") != user["id"]:
            raise _HttpError("Сайт не найден.", 404)
        conn = get_conn()
        try:
            owner = conn.execute("SELECT user_id FROM site_owners WHERE site_id = ?", (site_id,)).fetchone()
        finally:
            conn.close()
        if owner and int(owner[0]) != user["id"]:
            raise _HttpError("Сайт не найден.", 404)
        if is_demo_user(user) and not owner and not repo:
            raise _HttpError("Сайт не найден.", 404)
    return site



_IMAGE_MARKER_CLEAN_RE = re.compile(r"\[Изображение:\s*(assets/uploads/[^\s|\]]+)(?:\s*\|\s*([^\]]*))?\]", re.I)
_ATTACH_MARKER_CLEAN_RE = re.compile(r"\[Вложение:\s*([^\]]*)\]", re.I)


def _clean_request_text(text) -> str:
    """Убирает служебные маркеры вложений из текста запроса для отчёта заказчику."""
    s = str(text or "")

    def _img(m) -> str:
        name = (m.group(2) or "").strip() or Path(m.group(1)).name
        return f"(прикреплено изображение: {name})"

    s = _IMAGE_MARKER_CLEAN_RE.sub(_img, s)
    s = _ATTACH_MARKER_CLEAN_RE.sub(lambda m: f"(вложение: {m.group(1).strip()})", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _fmt_report_dt(value) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.strftime("%d.%m.%Y %H:%M")
    except Exception:
        return s


def build_client_report(tasks: list, site_name: str) -> dict:
    """«Отчёт для заказчика»: по каждой принятой задаче — что просили, что сделано, как проверить."""
    accepted = [t for t in tasks if t.get("status") == "accepted"]

    def _sort_key(t: dict):
        return (str(t.get("updated_at") or t.get("created_at") or ""), int(t.get("id") or 0))

    accepted.sort(key=_sort_key, reverse=True)
    items: list = []
    for t in accepted:
        detail = get_task_detail(int(t["id"])) or t
        attempts = detail.get("attempts") or []
        acc_attempts = [a for a in attempts if a.get("decision") == "accepted"]
        acc_att = acc_attempts[-1] if acc_attempts else (attempts[-1] if attempts else None)

        requested = _clean_request_text(detail.get("source_message")) or (detail.get("title") or "").strip()
        change = (detail.get("change") or "").strip()
        summary = (acc_att.get("summary") or "").strip() if acc_att else ""
        changed_files: list = []
        if acc_att:
            for f in list(acc_att.get("changed_files") or []) + list(acc_att.get("diff_files") or []):
                name = f.get("path") or f.get("file") if isinstance(f, dict) else f
                name = str(name or "").strip()
                if name and name not in changed_files:
                    changed_files.append(name)
        if not changed_files:
            changed_files = [str(f) for f in (detail.get("files") or []) if str(f).strip()]
        commit = (detail.get("accepted_commit_hash") or "").strip()
        done_parts = []
        if change:
            done_parts.append(change)
        if summary and summary.lower() != change.lower():
            done_parts.append(summary)
        if not done_parts:
            done_parts.append("Правка выполнена и применена к сайту.")
        what_done = " ".join(part if part.endswith((".", "!", "?")) else part + "." for part in done_parts)

        page = (detail.get("page") or "").strip()
        checks = list(dict.fromkeys(str(c).strip().rstrip(".") + "." for c in (detail.get("acceptance_checks") or []) if str(c).strip()))
        expected = (detail.get("expected_result") or "").strip()
        verify_pages = [page] if page else []
        for f in changed_files:
            if f.endswith(".html") and f not in verify_pages:
                verify_pages.append(f)
        if not verify_pages:
            verify_pages = ["index.html"]
        how_lines = [f"Откройте страницу {', '.join(verify_pages)} в предпросмотре сайта."]
        if expected:
            how_lines.append(f"Ожидаемый результат: {expected}")
        how_lines.extend(checks or ["Проверьте визуально, что изменение отображается на сайте."])

        accepted_at = ""
        if acc_att and acc_att.get("decided_at"):
            accepted_at = acc_att.get("decided_at")
        accepted_at = accepted_at or detail.get("updated_at") or ""

        items.append({
            "task_id": detail.get("id"),
            "code": (detail.get("source_message_id") or "").strip() or f"#{detail.get('id')}",
            "title": (detail.get("title") or "Обновление сайта").strip(),
            "accepted_at": accepted_at,
            "accepted_at_label": _fmt_report_dt(accepted_at),
            "what_requested": requested,
            "what_done": what_done,
            "changed_files": changed_files,
            "commit": commit,
            "commit_short": commit[:7] if commit else "",
            "pages": verify_pages,
            "expected_result": expected,
            "acceptance_checks": checks,
            "how_to_verify": how_lines,
            "attempts_count": len(attempts),
        })

    lines = [f"Отчёт для заказчика — сайт «{site_name}»", ""]
    if not items:
        lines.append("Пока нет принятых задач для отчёта заказчику.")
    for i, it in enumerate(items, 1):
        head = f"{i}. {it['title']} ({it['code']})"
        if it["accepted_at_label"]:
            head += f" — принято {it['accepted_at_label']}"
        lines.append(head)
        lines.append(f"   Что просили: {it['what_requested'] or '—'}")
        done = it["what_done"]
        if it["changed_files"]:
            done += f" (файлы: {', '.join(it['changed_files'])})"
        if it["commit_short"]:
            done += f" [коммит {it['commit_short']}]"
        lines.append(f"   Что сделано: {done}")
        lines.append("   Как проверить:")
        for h in it["how_to_verify"]:
            lines.append(f"     • {h}")
        lines.append("")
    text = "\n".join(lines).rstrip() + "\n"
    return {
        "site_name": site_name,
        "client_report": items,
        "client_report_count": len(items),
        "client_report_text": text,
    }


class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, data: dict, status: int = 200, extra_headers=None):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_internal_error(self):
        traceback.print_exc(file=sys.stderr)
        return self._send_json({"error": "Внутренняя ошибка сервера. Попробуйте ещё раз."}, 500)

    def _is_https_request(self) -> bool:
        proto = self.headers.get("X-Forwarded-Proto", "")
        if proto:
            first = proto.split(",")[0].strip().lower()
            return first == "https"
        return False

    def _get_client_ip(self) -> str:
        peer_ip = str(self.client_address[0]) if self.client_address else "unknown"
        # Доверяем X-Forwarded-For только при явном TRUST_PROXY=1 и подключении от локального прокси
        trust_proxy = os.environ.get("TRUST_PROXY", "").strip().lower() in ("1", "true", "yes")
        if trust_proxy and peer_ip in ("127.0.0.1", "::1"):
            xff = self.headers.get("X-Forwarded-For", "")
            if xff:
                return xff.split(",")[0].strip()
        return peer_ip

    def _get_current_user(self):
        raw_token = parse_session_cookie(self.headers.get("Cookie", ""))
        if not raw_token:
            return None
        return get_session_user(hash_session_token(raw_token))

    def _require_auth(self):
        user = self._get_current_user()
        if not user:
            self._send_json({"error": "Требуется вход в аккаунт."}, 401)
            return None
        return user

    def _require_site_auth(self):
        user = self._get_current_user()
        if not user:
            html = (
                "<!DOCTYPE html><html lang='ru'><head><meta charset='utf-8'>"
                "<title>Требуется вход</title>"
                "<style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#f8fafc;}"
                ".box{max-width:360px;padding:24px;border-radius:14px;background:#1e293b;border:1px solid #334155;text-align:center;}h2{margin:0 0 8px;font-size:18px;}p{margin:0 0 16px;font-size:14px;color:#cbd5e1;}"
                "button{padding:10px 18px;border:0;border-radius:8px;background:#2563eb;color:#fff;font-weight:600;cursor:pointer;}</style>"
                "</head><body><div class='box'><h2>Сессия истекла</h2>"
                "<p>Для просмотра предпросмотра войдите в аккаунт заново.</p>"
                "<button onclick=\"try{window.top.location.hash='#/login';window.top.location.reload();}catch(e){location.href='/#/login';}\">Войти заново</button>"
                "</div></body></html>"
            ).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return None
        return user

    @staticmethod
    def _public_user(user: dict) -> dict:
        return {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "avatar_data": user.get("avatar_data") or "",
            "settings": user.get("settings") if isinstance(user.get("settings"), dict) else {},
        }

    @staticmethod
    def _actor_label(user: dict) -> str:
        name = str(user.get("name") or "").strip()
        if name:
            return name
        email = str(user.get("email") or "").strip()
        if "@" in email:
            return email.split("@", 1)[0]
        return email or "Пользователь"

    def _send_bytes(self, data: bytes, name: str):
        mime, _ = mimetypes.guess_type(str(name))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_file(self, path: Path):
        if not path.exists() or not path.is_file():
            self.send_error(404, "File not found")
            return
        mime, _ = mimetypes.guess_type(str(path))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        raw_len = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_len)
        except ValueError:
            raise _HttpError("Некорректный заголовок Content-Length.", 400)
        if length < 0:
            raise _HttpError("Некорректный размер запроса.", 400)
        if length > MAX_BODY_BYTES:
            raise _HttpError("Размер тела запроса превышает 2 МБ.", 413)
        if length == 0:
            return {}
        raw_bytes = self.rfile.read(length)
        try:
            raw = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise _HttpError("Тело запроса должно быть в кодировке UTF-8.", 400)
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            raise _HttpError("Некорректный JSON в теле запроса.", 400)
        if not isinstance(parsed, dict):
            raise _HttpError("Ожидался JSON-объект.", 400)
        return parsed

    def _attach_agent_job(self, task: dict) -> dict:
        if not task:
            return task
        job = _get_agent_job(task["id"])
        if task.get("status") == "in_progress":
            if not job:
                # Задача осталась in_progress в БД после перезапуска сервера: возвращаем в confirmed и объясняем причину
                reason_msg = "Сервер перезапустился во время работы агента. Нажмите «Повторить», чтобы запустить задачу снова."
                update_task_fields(task["id"], {"status": "confirmed"})
                task["status"] = "confirmed"
                task["gate"] = evaluate_handover_gate(task)
                _set_agent_job(
                    task["id"],
                    status="error",
                    stage="Сервер перезапустился",
                    error=reason_msg,
                    reason="server_restart",
                    finished_at=time.time(),
                )
                add_audit(task["id"], "agent_interrupted", "Система", reason_msg)
                job = _get_agent_job(task["id"])
            elif job.get("status") == "running":
                started = job.get("started_at")
                if started:
                    job["elapsed_sec"] = max(0, int(time.time() - float(started)))
            elif job.get("status") in ("error", "timeout", "stopped"):
                # Фоновая задача уже завершилась ошибкой или остановкой, а статус в БД не успел обновиться
                update_task_fields(task["id"], {"status": "confirmed"})
                task["status"] = "confirmed"
                task["gate"] = evaluate_handover_gate(task)
        elif job and job.get("status") == "running" and job.get("started_at"):
            job["elapsed_sec"] = max(0, int(time.time() - float(job["started_at"])))
        if job:
            if job.get("status") != "running" and job.get("queued"):
                # Завершённая/остановленная задача больше не стоит в очереди.
                job.update(_QUEUE_CLEARED)
            task["agent_job"] = job
        return task

    def _read_voice_audio(self) -> tuple[bytes, str]:
        if self.headers.get("Transfer-Encoding") is not None:
            raise VoiceBadAudioError("Передача chunked не поддерживается.")
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise VoiceBadAudioError("Пустой аудиофайл.")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise VoiceBadAudioError("Некорректный заголовок Content-Length.") from exc
        if length <= 0:
            raise VoiceBadAudioError("Пустой аудиофайл.")
        if length > MAX_AUDIO_BYTES:
            raise VoiceTooLargeError("Аудиофайл слишком большой (максимум 10 МБ).")
        raw_body = self.rfile.read(length)
        content_type = (self.headers.get("Content-Type") or "application/octet-stream").strip()
        if content_type.lower().startswith("multipart/form-data"):
            try:
                header_bytes = ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode("latin-1")
                msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + raw_body)
                if msg.is_multipart():
                    fallback_part = None
                    for part in msg.iter_parts():
                        name = part.get_param("name", header="content-disposition")
                        payload = part.get_payload(decode=True)
                        if not payload:
                            continue
                        if name in ("audio", "file"):
                            return payload, part.get_content_type()
                        if fallback_part is None:
                            fallback_part = (payload, part.get_content_type())
                    if fallback_part is not None:
                        return fallback_part
            except Exception as exc:
                raise VoiceBadAudioError(f"Некорректный multipart-запрос: {exc}") from exc
            raise VoiceBadAudioError("В multipart-запросе не найден аудиофайл.")
        return raw_body, content_type

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        try:
            # 1. Мульти-сайтовая раздача live & staging (требует авторизации)
            if path.startswith("/site/s/"):
                user = self._require_site_auth()
                if not user:
                    return
                parts = [unquote(part) for part in path[len("/site/s/") :].split("/")]
                if parts:
                    match = next((site for site in list_sites() if site["slug"] == parts[0]), None)
                    if not match:
                        return self.send_error(404, "Site not found")
                    require_site_access(user, match["id"])
                if len(parts) >= 2 and parts[1] == "live":
                    rel_asset = "/".join(parts[2:]) if len(parts) >= 3 else "index.html"
                    return self._send_file(safe_asset(get_site_workspace_dir(parts[0]), rel_asset))
                if len(parts) >= 3 and parts[1] == "before" and parts[2].isdigit():
                    # Версия сайта ДО правки задачи: родительский коммит коммита принятия.
                    task = get_task_detail(int(parts[2]), user_id=user['id'])
                    if not task or task["site_id"] != match["id"]:
                        return self.send_error(404, "Task not found")
                    commit = str(task.get("accepted_commit_hash") or "").strip()
                    if not commit:
                        commit = str(get_task_rollback_data(int(parts[2]))[0] or "").strip()
                    rel_asset = "/".join(parts[3:]) if len(parts) >= 4 else "index.html"
                    if not commit:
                        return self._send_file(safe_asset(get_site_workspace_dir(parts[0]), rel_asset))
                    try:
                        data = read_site_file_before_commit(parts[0], commit, rel_asset)
                    except GitOpError:
                        data = None
                    if data is None:
                        return self.send_error(404, "Before version not found")
                    return self._send_bytes(data, rel_asset)
                if len(parts) >= 4 and parts[1] == "staging" and parts[2].isdigit() and parts[3].isdigit():
                    task = get_task_detail(int(parts[2]), user_id=user['id'])
                    if not task or task["site_id"] != match["id"]:
                        return self.send_error(404, "Task not found")
                    root = SITE_STAGING_DIR / f"task_{parts[2]}" / f"attempt_{parts[3]}"
                    rel_asset = "/".join(parts[4:]) if len(parts) >= 5 else "index.html"
                    return self._send_file(safe_asset(root, rel_asset))

            # 2. Обратная совместимость для основного сайта (требует авторизации)
            if path == "/site/live" or path == "/site/live/" or path.startswith("/site/live/") or path.startswith("/site/staging/"):
                user = self._require_site_auth()
                if not user:
                    return
                if path.startswith("/site/live") and is_demo_user(user):
                    return self.send_error(404, "Site not found")
                if path == "/site/live" or path == "/site/live/":
                    return self._send_file(SITE_WORKSPACE_DIR / "index.html")
                if path.startswith("/site/live/"):
                    fname = path[len("/site/live/") :]
                    if fname in ALLOWED_FILES:
                        return self._send_file(SITE_WORKSPACE_DIR / fname)
                    return self.send_error(403, "Forbidden by sandbox")
                if path.startswith("/site/staging/"):
                    parts = path[len("/site/staging/") :].split("/")
                    if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2] in ALLOWED_FILES:
                        task = get_task_detail(int(parts[0]), user_id=user['id'])
                        if not task:
                            return self.send_error(404, "Task not found")
                        require_site_access(user, task["site_id"])
                        return self._send_file(SITE_STAGING_DIR / f"task_{parts[0]}" / f"attempt_{parts[1]}" / parts[2])
                    return self.send_error(404, "Staging file not found")

            # 2.5. Текущий пользователь
            if path.startswith("/api/sites/"):
                parts = path.strip("/").split("/")
                if len(parts) == 3 and parts[2].isdigit():
                    site_id_int = int(parts[2])
                    site_obj = require_site_access(user, site_id_int)
                    if not site_obj:
                        return self._send_json({"error": "Сайт не найден."}, 404)
                    body = self._read_json_body()
                    new_name = str(body.get("name", "")).strip()
                    if not new_name:
                        return self._send_json({"error": "Введите новое название сайта."}, 400)
                    updated_site = rename_site(site_id_int, new_name)
                    add_site_audit(site_id_int, "site_renamed", self._actor_label(user), f"Сайт переименован в «{new_name}».", user_id=user["id"])
                    return self._send_json({"site": updated_site})

            if path == "/api/me":
                user = self._get_current_user()
                optional = (query.get("optional", [""])[0] == "1")
                demo_enabled = os.environ.get("ENABLE_DEMO_LOGIN") == "1"
                if not user:
                    if optional:
                        return self._send_json({"user": None, "demo_login_enabled": demo_enabled}, 200)
                    return self._send_json({"error": "Требуется вход в аккаунт."}, 401)
                return self._send_json({"user": self._public_user(user), "demo_login_enabled": demo_enabled})

            if path.startswith("/api/"):
                user = self._require_auth()
                if not user:
                    return
                api_parts = path.strip("/").split("/")
                if len(api_parts) >= 3 and api_parts[1] == "tasks" and api_parts[2].isdigit():
                    task = get_task_detail(int(api_parts[2]), user_id=user["id"])
                    if not task:
                        return self._send_json({"error": "Задача не найдена"}, 404)
                    require_site_access(user, task["site_id"])
                if "site_id" in query:
                    require_site_access(
                        user,
                        _parse_site_id(query["site_id"][0]),
                        allow_archived=(path == "/api/audit"),
                    )

            # 3. API: общее состояние
            if path == "/api/state":
                cfg = load_env_config()
                sites = visible_sites(user["id"])
                req_site_id = _parse_site_id(query["site_id"][0], default=None) if "site_id" in query else None
                default_site = next((s for s in sites if is_demo_study_site(s)), None) if is_demo_user(user) else None
                active_site = next((s for s in sites if s["id"] == req_site_id), None) or default_site or (sites[0] if sites else None)
                sid = active_site["id"] if active_site else 1
                slug = active_site["slug"] if active_site else PRIMARY_SITE_SLUG

                tasks = list_tasks(site_id=sid, include_details=True, user_id=user['id']) if active_site else []
                for t in tasks:
                    t["gate"] = evaluate_handover_gate(t)
                    self._attach_agent_job(t)

                has_llm = bool(cfg.get("LLM_API_KEY")) or bool(ollama_endpoint(cfg.get("LLM_BASE_URL", "")))
                return self._send_json(
                    {
                        "sites": sites,
                        "active_site": active_site,
                        "tasks": tasks,
                    "stats": compute_stats(site_id=sid) if active_site else {},
                    "git_log": _get_git_cached(slug)[0] if active_site else [],
                    "version_tree": _get_git_cached(slug)[1] if active_site else None,
                    "allowed_files": get_site_allowed_files(slug) if active_site else [],
                        "has_env_api_key": has_llm,
                        "default_mode": "api" if has_llm else "demo",
                        "default_agent_mode": default_agent_mode(),
                        "default_model": cfg.get("LLM_MODEL", "qwen3:4b"),
                        "default_base_url": cfg.get("LLM_BASE_URL", "http://127.0.0.1:11434/v1"),
                    }
                )

            if path == "/api/voice/status":
                return self._send_json(get_voice_status())

            if path == "/api/audit":
                req_site_id = _parse_site_id(query.get("site_id", [None])[0], default=1)
                return self._send_json({"items": list_site_audit(req_site_id, user_id=user["id"])})

            if path == "/api/constructor/status":
                bypass = str(query.get("fresh", [""])[0]).lower() in ("1", "true", "yes")
                return self._send_json(get_constructor_ai_status(bypass_cache=bypass))

            if path == "/api/constructor/draft":
                req_site_id = _parse_site_id(query.get("site_id", [None])[0], default=1)
                page_file = str(query.get("page", ["index.html"])[0] or "index.html").strip()[:120]
                draft = get_constructor_draft(req_site_id, user["id"], page_file)
                return self._send_json({"draft": draft})

            if path.startswith("/api/tasks/"):
                parts = path.strip("/").split("/")
                if len(parts) == 3 and parts[2].isdigit():
                    task = get_task_detail(int(parts[2]))
                    if not task:
                        return self._send_json({"error": "Задача не найдена"}, 404)
                    task["gate"] = evaluate_handover_gate(task)
                    self._attach_agent_job(task)
                    return self._send_json(task)

            if path == "/api/report":
                req_site_id = _parse_site_id(query["site_id"][0], default=1) if "site_id" in query else 1
                site = get_site(req_site_id) or get_site(1)
                sid = site["id"] if site else 1
                site_name = site["name"] if site else "Центр «Открытый город»"
                tasks = list_tasks(site_id=sid, user_id=user["id"])
                accepted = [t for t in tasks if t["status"] == "accepted"]
                lines = [f"Отчёт по обновлениям сайта «{site_name}»\n"]
                items = []
                if not accepted:
                    lines.append("Пока нет принятых правок.")
                for i, t in enumerate(accepted, 1):
                    title_clean = (t.get("title") or "Обновление сайта").strip()
                    change_clean = (t.get("change") or "").strip()
                    checks_list = [c.strip() for c in (t.get("acceptance_checks") or []) if str(c).strip()]
                    checks_txt = "\n".join(f"  • {c}" for c in checks_list) if checks_list else "  • Визуальная проверка на сайте"
                    files_list = list(t.get("files") or [])
                    items.append({"index": i, "title": title_clean, "change": change_clean, "files": files_list, "checks": checks_list})
                    lines.append(
                        f"{i}. {title_clean}\n"
                        f"Что сделано: {change_clean or 'Правка применена'}\n"
                        f"Затронутые страницы: {', '.join(files_list) or 'уточняются'}\n"
                        f"Как проверить:\n{checks_txt}\n"
                    )
                plain_report = "\n".join(lines)
                client = build_client_report(tasks, site_name)
                return self._send_json({
                    "site_name": site_name,
                    "markdown": plain_report,
                    "plain_text": plain_report,
                    "items": items,
                    "accepted_count": len(accepted),
                    "stats": compute_stats(site_id=sid, user_id=user["id"]),
                    "client_report": client["client_report"],
                    "client_report_count": client["client_report_count"],
                    "client_report_text": client["client_report_text"],
                })

            if path == "/api/client-report":
                req_site_id = _parse_site_id(query["site_id"][0], default=1) if "site_id" in query else 1
                site = get_site(req_site_id) or get_site(1)
                sid = site["id"] if site else 1
                site_name = site["name"] if site else "Центр «Открытый город»"
                tasks = list_tasks(site_id=sid, user_id=user["id"])
                return self._send_json(build_client_report(tasks, site_name))

            # 4. Фронтенд (безопасная проверка пути через is_relative_to)
            if path == "/" or path == "/index.html":
                return self._send_file(FRONTEND_DIR / "index.html")
            frontend_root = FRONTEND_DIR.resolve()
            static_candidate = (frontend_root / path.lstrip("/")).resolve()
            if static_candidate.is_relative_to(frontend_root) and static_candidate.is_file():
                return self._send_file(static_candidate)

            self.send_error(404, "Not found")
        except _HttpError as e:
            return self._send_json({"error": e.message, **e.extra}, e.status)
        except GitOpError as e:
            return self._send_json({"error": e.message, "conflicts": e.conflicts}, e.status)
        except SandboxViolation as e:
            # Например, у сайта нет index.html (пустой репозиторий): раньше это давало HTTP 500.
            return self._send_json({"error": f"Файл сайта недоступен: {e}"}, 404)
        except Exception:
            return self._send_internal_error()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            user = self._require_auth()
            if not user:
                return

            # Переименование и перенастройка подключения сайта: PATCH /api/sites/<id>
            if path.startswith("/api/sites/"):
                parts = path.strip("/").split("/")
                if len(parts) == 3 and parts[2].isdigit():
                    site_id_int = int(parts[2])
                    site_obj = require_site_access(user, site_id_int)
                    if not site_obj:
                        return self._send_json({"error": "Сайт не найден."}, 404)
                    body = self._read_json_body()
                    actor = self._actor_label(user)
                    changed = []
                    # Учебный эталон «Центр „Открытый город“»: демо-аккаунт общий для всех
                    # посетителей, поэтому гостям нельзя менять его название и домен.
                    if (
                        is_demo_user(user)
                        and (is_primary_site_record(site_obj) or is_demo_study_site(site_obj))
                        and ("name" in body or "domain" in body)
                    ):
                        req_name = str(body.get("name", "") or "").strip() if "name" in body else None
                        req_domain = str(body.get("domain", "") or "").strip() if "domain" in body else None
                        if (req_name is not None and req_name != (site_obj.get("name") or "")) or (
                            req_domain and req_domain != (site_obj.get("domain") or "")
                        ):
                            return self._send_json({"error": PRIMARY_SITE_METADATA_PROTECTED_MESSAGE}, 403)
                    if "name" in body:
                        new_name = str(body.get("name", "")).strip()
                        if not new_name:
                            return self._send_json({"error": "Введите новое название сайта."}, 400)
                        if len(new_name) > 120:
                            return self._send_json({"error": "Название сайта не должно превышать 120 символов."}, 400)
                        if new_name != site_obj["name"]:
                            rename_site(site_id_int, new_name)
                            changed.append("название")
                    if "domain" in body:
                        new_domain = str(body.get("domain", "")).strip()
                        if len(new_domain) > 120:
                            return self._send_json({"error": "Домен сайта не должен превышать 120 символов."}, 400)
                        if new_domain and new_domain != (site_obj.get("domain") or ""):
                            update_site_domain(site_id_int, new_domain)
                            changed.append("домен")
                    repo_url = str(body.get("repository_url", "") or "").strip()
                    if repo_url:
                        slug = site_obj["slug"]
                        if slug == PRIMARY_SITE_SLUG:
                            return self._send_json({"error": "Учебный сайт кейса нельзя переподключить к репозиторию."}, 400)
                        token = str(body.get("repository_token", "") or "")
                        if is_demo_user(user) and token:
                            return self._send_json({"error": "Для закрытого репозитория войдите в личный аккаунт: демо общее для посетителей."}, 403)
                        if any(task["status"] == "in_progress" for task in list_tasks(site_id=site_id_int)):
                            return self._send_json({"error": "Дождитесь окончания работы агента над этим сайтом и повторите."}, 409)
                        current = repository_metadata(slug) or {}
                        branch = str(body.get("branch", "") or "").strip()
                        site_path = str(body.get("site_path", "") or "").strip()
                        same = (
                            current
                            and not token
                            and current.get("url") == repo_url
                            and (not branch or current.get("branch") == branch)
                            and site_path == (current.get("site_path") or "")
                        )
                        if not same:
                            temp, repo = prepare_import(repo_url, branch, site_path, token)
                            try:
                                replace_import(slug, temp, repo, user["id"])
                            except Exception:
                                if temp.exists():
                                    remove_import(temp)
                                raise
                            changed.append("репозиторий")
                    if changed:
                        add_site_audit(site_id_int, "site_settings_updated", actor, "Обновлены настройки сайта: " + ", ".join(changed) + ".", user_id=user["id"])
                    updated_site = get_site(site_id_int)
                    repo_meta = repository_metadata(updated_site["slug"])
                    if repo_meta:
                        updated_site["repository"] = {key: repo_meta[key] for key in ("url", "branch", "site_path")}
                    updated_site["allowed_files"] = get_site_allowed_files(updated_site["slug"])
                    return self._send_json({"site": updated_site})
                return self._send_json({"error": "Не найдено."}, 404)

            if path == "/api/me":
                body = self._read_json_body()
                new_name = None
                new_pw_hash = None
                new_avatar = None
                new_settings = None

                if "name" in body:
                    ok_n, name_or_err = validate_name(body.get("name", ""))
                    if not ok_n:
                        return self._send_json({"error": name_or_err}, 400)
                    new_name = name_or_err

                if "new_password" in body:
                    client_ip = self._get_client_ip()
                    if not check_password_change_rate_limit(client_ip, user["id"]):
                        return self._send_json(
                            {"error": "Слишком много неверных попыток смены пароля. Попробуйте позже."},
                            429,
                        )
                    cur_pw = str(body.get("current_password", ""))
                    new_pw = str(body.get("new_password", ""))
                    full_user = get_user_by_id(user["id"])
                    if not full_user or not verify_password(cur_pw, full_user.get("password_hash", "")):
                        record_password_change_failure(client_ip, user["id"])
                        return self._send_json({"error": "Текущий пароль указан неверно."}, 400)
                    ok_p, pw_or_err = validate_password(new_pw)
                    if not ok_p:
                        return self._send_json({"error": pw_or_err}, 400)
                    if pw_or_err == cur_pw:
                        return self._send_json({"error": "Новый пароль должен отличаться от текущего."}, 400)
                    new_pw_hash = hash_password(pw_or_err)

                if "avatar_data" in body:
                    av = str(body.get("avatar_data") or "").strip()
                    if av:
                        if len(av) > MAX_AVATAR_LEN:
                            return self._send_json({"error": "Файл аватара слишком большой (максимум ~160 КБ)."}, 400)
                        if not _AVATAR_DATA_RE.match(av):
                            return self._send_json({"error": "Аватар должен быть изображением PNG, JPEG, WebP или GIF."}, 400)
                    new_avatar = av

                if "settings" in body:
                    raw_s = body.get("settings")
                    if not isinstance(raw_s, dict):
                        return self._send_json({"error": "Поле settings должно быть объектом."}, 400)
                    merged = dict(user.get("settings") or {})
                    if "theme" in raw_s and raw_s["theme"] in ("light", "dark", "system"):
                        merged["theme"] = raw_s["theme"]
                    if "previewTab" in raw_s and raw_s["previewTab"] in ("before", "after"):
                        merged["previewTab"] = raw_s["previewTab"]
                    if "notifyAgentReady" in raw_s:
                        merged["notifyAgentReady"] = bool(raw_s["notifyAgentReady"])
                    if "notifyPendingTasks" in raw_s:
                        merged["notifyPendingTasks"] = bool(raw_s["notifyPendingTasks"])
                    if "onboarded" in raw_s:
                        merged["onboarded"] = bool(raw_s["onboarded"])
                    if "ai_mode" in raw_s and raw_s["ai_mode"] in ("api", "demo"):
                        merged["ai_mode"] = raw_s["ai_mode"]
                    new_settings = merged

                updated_user = update_user_profile(
                    user["id"],
                    name=new_name,
                    password_hash=new_pw_hash,
                    avatar_data=new_avatar,
                    settings=new_settings,
                )
                if new_pw_hash is not None:
                    clear_password_change_failures(user["id"])
                    cur_raw_token = parse_session_cookie(self.headers.get("Cookie", ""))
                    cur_token_hash = hash_session_token(cur_raw_token) if cur_raw_token else ""
                    delete_other_sessions(user["id"], cur_token_hash)
                return self._send_json({"user": self._public_user(updated_user)})

            self.send_error(404, "Not found")
        except _HttpError as e:
            return self._send_json({"error": e.message, **e.extra}, e.status)
        except RepositoryError as e:
            return self._send_json(e.to_dict(), e.status)
        except Exception:
            return self._send_internal_error()

    def do_DELETE(self):
        try:
            user = self._require_auth()
            if not user:
                return
            actor = self._actor_label(user)
            uid = user["id"]
            parts = urlparse(self.path).path.strip("/").split("/")
            if len(parts) != 3 or parts[0] != "api" or parts[1] not in {"tasks", "sites"} or not parts[2].isdigit():
                return self.send_error(404, "Not found")
            if parts[1] == "sites":
                site_id = int(parts[2])
                target_site = next((site for site in visible_sites(uid) if site["id"] == site_id), None)
                if not target_site:
                    return self._send_json({"error": "Сайт не найден."}, 404)
                if is_primary_site_record(target_site) or (is_demo_user(user) and is_demo_study_site(target_site)):
                    return self._send_json({"error": PRIMARY_SITE_PROTECTED_MESSAGE}, 403)
                conn = get_conn()
                try:
                    running = conn.execute(
                        "SELECT id FROM tasks WHERE site_id = ? AND status = 'in_progress'", (site_id,)
                    ).fetchone()
                    if running:
                        return self._send_json({"error": "Дождитесь завершения работы агента на этом сайте."}, 409)
                finally:
                    conn.close()
                archive_site(site_id, user_id=uid)
                add_site_audit(
                    site_id,
                    "site_archived",
                    actor,
                    f"Сайт #{site_id} («{target_site['name']}») скрыт пользователем {actor}.",
                    {"site_id": site_id, "site_name": target_site["name"]},
                    user_id=uid,
                )
                return self._send_json({"ok": True})
            task_id = int(parts[2])
            task = get_task_detail(task_id, user_id=user["id"])
            if not task:
                return self._send_json({"error": "Правка не найдена."}, 404)
            require_site_access(user, task["site_id"])
            if task["status"] == "in_progress":
                return self._send_json({"error": "Нельзя удалить правку, пока агент сейчас над ней работает."}, 409)
            conn = get_conn()
            try:
                with conn:
                    # Связанные attempts, attempt_files, task_questions и audit_log удаляются через ON DELETE CASCADE
                    deleted = conn.execute(
                        "DELETE FROM tasks WHERE id = ? AND status != 'in_progress' RETURNING id",
                        (task_id,),
                    ).fetchone()
            finally:
                conn.close()
            if not deleted:
                return self._send_json({"error": "Правка не найдена или агент сейчас над ней работает."}, 409)
            add_site_audit(
                task["site_id"],
                "task_deleted",
                actor,
                f"Правка #{task_id} («{task['title']}») удалена пользователем {actor}.",
                {"task_id": task_id, "title": task["title"], "previous_status": task["status"]},
                user_id=uid,
            )
            return self._send_json({"ok": True})
        except _HttpError as e:
            return self._send_json({"error": e.message, **e.extra}, e.status)
        except Exception:
            return self._send_internal_error()

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            user = None
            if path.startswith("/api/"):
                user = self._require_auth()
                if not user:
                    return

            if path == "/api/constructor/draft":
                body = self._read_json_body()
                site_id = _parse_site_id(body.get("site_id", 1), default=1)
                require_site_access(user, site_id)
                page_file = str(body.get("page_file", "index.html") or "index.html").strip()[:120]
                if body.get("clear"):
                    delete_constructor_draft(site_id, user["id"], page_file)
                    return self._send_json({"ok": True, "draft": None})
                changes = body.get("changes")
                if changes is None:
                    changes = []
                if not isinstance(changes, list):
                    return self._send_json({"error": "Поле changes должно быть списком."}, 400)
                gen_page = body.get("generated_page")
                if gen_page is not None and not isinstance(gen_page, dict):
                    return self._send_json({"error": "Поле generated_page должно быть объектом."}, 400)
                chat_history = body.get("chat_history")
                if chat_history is not None and not isinstance(chat_history, list):
                    return self._send_json({"error": "Поле chat_history должно быть списком."}, 400)
                saved = save_constructor_draft(site_id, user["id"], page_file, changes, gen_page, chat_history=chat_history)
                return self._send_json({"ok": True, "draft": saved})

            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
                task_id = int(parts[2])
                task = get_task_detail(task_id, user_id=user["id"])
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                require_site_access(user, task["site_id"])
                body = self._read_json_body()

                # Запрещаем прямую запись служебных полей (коммиты, снапшоты, исходное сообщение)
                forbidden = [k for k in body.keys() if k not in _PUT_EDITABLE_FIELDS]
                if forbidden:
                    return self._send_json(
                        {"error": f"Поля {', '.join(forbidden)} нельзя изменять напрямую через PUT /api/tasks/:id."},
                        400,
                    )

                was_confirmed = task["human_confirmed"]
                was_status = task["status"]
                slug = task.get("site_slug", PRIMARY_SITE_SLUG)

                # Если меняется что-то кроме in_chat, проверяем, что задача не закрыта и не в работе
                only_in_chat = set(body.keys()) <= {"in_chat"}
                if not only_in_chat and was_status in ("accepted", "rolled_back", "declined", "in_progress"):
                    return self._send_json(
                        {"error": f"Нельзя редактировать задачу в статусе «{was_status}»."},
                        409,
                    )

                clean_payload = {}
                if "status" in body:
                    req_status = str(body.get("status") or "").strip()
                    if req_status not in VALID_TASK_STATUSES:
                        return self._send_json({"error": f"Недопустимый статус задачи: «{req_status}»."}, 400)
                    if req_status != "declined":
                        return self._send_json(
                            {"error": f"Через PUT нельзя переводить задачу в статус «{req_status}». Используйте соответствующие действия."},
                            400,
                        )
                    _ensure_transition(was_status, "declined")
                    clean_payload["status"] = "declined"

                if "files" in body:
                    raw_files = body["files"]
                    if not isinstance(raw_files, list):
                        return self._send_json({"error": "Поле files должно быть списком файлов."}, 400)
                    validated_files = []
                    for raw_f in raw_files:
                        try:
                            vf = validate_filename(str(raw_f), slug)
                        except SandboxViolation as sv:
                            return self._send_json({"error": f"Недопустимый путь к файлу: {sv}"}, 400)
                        if vf not in validated_files:
                            validated_files.append(vf)
                    clean_payload["files"] = validated_files

                for str_field in ("title", "page", "change", "expected_result", "out_of_scope_warning"):
                    if str_field in body:
                        clean_payload[str_field] = str(body[str_field] or "")[:4000]

                for list_field in ("acceptance_checks", "questions", "unresolved_critical_questions"):
                    if list_field in body:
                        val = body[list_field]
                        if not isinstance(val, list):
                            return self._send_json({"error": f"Поле {list_field} должно быть списком."}, 400)
                        cleaned_list = [str(x).strip()[:1000] for x in val if str(x).strip()]
                        if list_field == "acceptance_checks" and not cleaned_list and clean_payload.get("status") != "declined":
                            return self._send_json({"error": "Добавьте хотя бы один критерий приёмки."}, 400)
                        clean_payload[list_field] = cleaned_list

                for bool_field in ("in_chat", "human_confirmed"):
                    if bool_field in body:
                        clean_payload[bool_field] = bool(body[bool_field])

                update_task_fields(task_id, clean_payload)
                updated = get_task_detail(task_id)
                gate = evaluate_handover_gate(updated)

                if updated["status"] in ("draft", "confirmed") and clean_payload.get("status") != "declined":
                    new_status = "confirmed" if gate["can_handover"] else "draft"
                    if new_status != updated["status"]:
                        update_task_fields(task_id, {"status": new_status})
                        updated = get_task_detail(task_id)

                actor = self._actor_label(user) if user else "Человек"
                uid = user["id"] if user else None
                snap = _card_snapshot(updated)
                if clean_payload.get("status") == "declined" and was_status != "declined":
                    add_audit(
                        task_id,
                        "task_declined",
                        actor,
                        "Задача отклонена как выходящая за рамки / небезопасная.",
                        details={"card_snapshot": snap},
                        user_id=uid,
                    )
                elif clean_payload.get("human_confirmed") and not was_confirmed:
                    add_audit(
                        task_id,
                        "task_confirmed",
                        actor,
                        "Человек проверил и подтвердил карточку задачи.",
                        details={"card_snapshot": snap},
                        user_id=uid,
                    )
                elif not only_in_chat:
                    add_audit(
                        task_id,
                        "card_updated",
                        actor,
                        "Карточка задачи сохранена.",
                        details={"card_snapshot": snap},
                        user_id=uid,
                    )

                updated = get_task_detail(task_id)
                updated["gate"] = evaluate_handover_gate(updated)
                self._attach_agent_job(updated)
                return self._send_json(updated)

            self.send_error(404, "Not found")
        except _HttpError as e:
            return self._send_json({"error": e.message, **e.extra}, e.status)
        except SandboxViolation as e:
            return self._send_json({"error": f"Блокировка песочницы: {e}"}, 400)
        except ValueError as e:
            return self._send_json({"error": str(e)}, 400)
        except Exception:
            return self._send_internal_error()

    def _handle_site_image_upload(self, user, site_id: int):
        site_obj = require_site_access(user, site_id)
        if not site_obj:
            return self._send_json({"error": "Сайт не найден."}, 404)
        if self.headers.get("Transfer-Encoding") is not None:
            return self._send_json({"error": "Передача chunked не поддерживается."}, 400)
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return self._send_json({"error": "Некорректный заголовок Content-Length."}, 400)
        if length <= 0:
            return self._send_json({"error": "Файл изображения не передан."}, 400)
        if length > MAX_IMAGE_BYTES + 64 * 1024:
            self.close_connection = True
            return self._send_json({"error": "Изображение слишком большое (максимум 5 МБ)."}, 413)
        raw = self.rfile.read(length)
        content_type = (self.headers.get("Content-Type") or "").strip()
        filename = ""
        data = b""
        if content_type.lower().startswith("multipart/form-data"):
            try:
                header_bytes = ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode("latin-1")
                msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + raw)
                if msg.is_multipart():
                    for part in msg.iter_parts():
                        fname = part.get_filename()
                        payload = part.get_payload(decode=True)
                        if fname is not None or part.get_param("name", header="content-disposition") in ("file", "image"):
                            filename = fname or ""
                            data = payload or b""
                            break
            except Exception:
                return self._send_json({"error": "Некорректный multipart-запрос."}, 400)
            if not filename and not data:
                return self._send_json({"error": "В запросе не найден файл изображения."}, 400)
        else:
            filename = unquote(self.headers.get("X-File-Name", "") or "")
            data = raw
        try:
            result = save_site_image(site_obj["slug"], filename, data, author_name=self._actor_label(user))
        except UploadError as exc:
            return self._send_json({"error": exc.message}, exc.status)
        add_site_audit(
            site_id, "image_uploaded", self._actor_label(user),
            f"Загружено изображение «{result['name']}» → {result['path']}.",
            {"path": result["path"], "size": result["size"], "commit": result.get("commit", "")},
            user_id=user["id"],
        )
        return self._send_json(result, 201)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        parts = path.strip("/").split("/")

        try:
            # Маршруты авторизации (доступны без сессии)
            if path == "/api/demo-login":
                if os.environ.get("ENABLE_DEMO_LOGIN") != "1":
                    return self._send_json(
                        {"error": "Демо-вход отключён на этом сервере. Войдите по почте и паролю или зарегистрируйтесь."},
                        403,
                    )
                from shutil import copytree
                from backend.sandbox import get_site_original_dir

                session_user = self._get_current_user()
                user = session_user if is_demo_user(session_user) and session_user["email"] != "demo@notamedia.invalid" else None
                if user is None:
                    client_ip = "demo:" + self._get_client_ip()
                    if not check_register_rate_limit(client_ip):
                        return self._send_json({"error": "Слишком много попыток входа в демо. Попробуйте позже."}, 429)
                    record_register_attempt(client_ip)
                    guest_id = secrets.token_hex(8)
                    email = f"demo-{guest_id}@notamedia.invalid"
                    user = create_user(email, "Демо-аккаунт", hash_password(secrets.token_urlsafe(32)))
                    if not user:
                        return self._send_json({"error": "Не удалось открыть демо-аккаунт."}, 503)
                    demo_site = create_site(
                        "Центр «Открытый город»", f"open-city-{guest_id}.local",
                        "Учебный сайт", owner_user_id=user["id"],
                    )
                    copytree(get_site_original_dir(), get_site_original_dir(demo_site["slug"]))
                    ensure_workspace_initialized(demo_site["slug"])
                    update_user_profile(user["id"], settings={"onboarded": True})
                    user = get_user_by_email(email) or user
                raw_token, token_hash = generate_session_token()
                create_session(user["id"], token_hash, ttl_seconds=SESSION_TTL_SECONDS)
                cookie = build_session_cookie(raw_token, secure=self._is_https_request(), max_age=SESSION_TTL_SECONDS)
                return self._send_json({"user": self._public_user(user)}, 200, extra_headers=[("Set-Cookie", cookie)])
            if path == "/api/logout":
                raw_token = parse_session_cookie(self.headers.get("Cookie", ""))
                if raw_token:
                    delete_session(hash_session_token(raw_token))
                cookie = build_clear_session_cookie(secure=self._is_https_request())
                return self._send_json({"ok": True}, 200, extra_headers=[("Set-Cookie", cookie)])

            if path == "/api/register":
                client_ip = self._get_client_ip()
                if not check_register_rate_limit(client_ip):
                    return self._send_json(
                        {"error": "Слишком много попыток регистрации. Попробуйте позже."},
                        429,
                    )
                body = self._read_json_body()
                ok_name, name_or_err = validate_name(body.get("name", ""))
                if not ok_name:
                    return self._send_json({"error": name_or_err}, 400)
                ok_email, email_or_err = validate_email(body.get("email", ""))
                if not ok_email:
                    return self._send_json({"error": email_or_err}, 400)
                if is_demo_user({"email": email_or_err}):
                    return self._send_json({"error": "Укажите свой адрес электронной почты."}, 400)
                ok_pass, pass_or_err = validate_password(body.get("password", ""))
                if not ok_pass:
                    return self._send_json({"error": pass_or_err}, 400)

                record_register_attempt(client_ip)
                pw_hash = hash_password(pass_or_err)
                created = create_user(email=email_or_err, name=name_or_err, password_hash=pw_hash)
                if not created:
                    return self._send_json(
                        {"error": "Пользователь с такой почтой уже зарегистрирован."},
                        409,
                    )
                raw_token, token_hash = generate_session_token()
                create_session(created["id"], token_hash, ttl_seconds=SESSION_TTL_SECONDS)
                cookie = build_session_cookie(
                    raw_token,
                    secure=self._is_https_request(),
                    max_age=SESSION_TTL_SECONDS,
                )
                return self._send_json(
                    {"user": self._public_user(created)},
                    201,
                    extra_headers=[("Set-Cookie", cookie)],
                )

            if path == "/api/login":
                body = self._read_json_body()
                email_norm = normalize_email(body.get("email", ""))
                password = str(body.get("password", ""))
                client_ip = self._get_client_ip()

                if not check_login_rate_limit(client_ip, email_norm):
                    return self._send_json(
                        {"error": "Слишком много неудачных попыток входа. Попробуйте позже."},
                        429,
                    )

                user_row = get_user_by_email(email_norm) if email_norm else None
                if not user_row or not verify_password(password, user_row["password_hash"]):
                    record_login_failure(client_ip, email_norm)
                    return self._send_json({"error": "Неверный email или пароль"}, 401)

                clear_login_failures(client_ip, email_norm)
                raw_token, token_hash = generate_session_token()
                create_session(user_row["id"], token_hash, ttl_seconds=SESSION_TTL_SECONDS)
                cookie = build_session_cookie(
                    raw_token,
                    secure=self._is_https_request(),
                    max_age=SESSION_TTL_SECONDS,
                )
                return self._send_json(
                    {"user": self._public_user(user_row)},
                    200,
                    extra_headers=[("Set-Cookie", cookie)],
                )

            # Все остальные /api/* требуют авторизации
            user = None
            if path.startswith("/api/"):
                user = self._require_auth()
                if not user:
                    return

            if path == "/api/voice/transcribe":
                try:
                    audio_bytes, ct = self._read_voice_audio()
                    lang = (parse_qs(parsed.query).get("lang", ["ru"])[0] or "ru").strip()
                    result = transcribe_audio(audio_bytes, content_type=ct, language=lang)
                    return self._send_json(result, 200)
                except VoiceTooLargeError as exc:
                    return self._send_json({"error": str(exc)}, 413)
                except VoiceBadAudioError as exc:
                    return self._send_json({"error": str(exc)}, 400)
                except VoiceUnavailableError as exc:
                    return self._send_json({"error": str(exc)}, 503)

            upload_parts = path.strip("/").split("/")
            if (len(upload_parts) == 4 and upload_parts[0] == "api" and upload_parts[1] == "sites"
                    and upload_parts[2].isdigit() and upload_parts[3] == "uploads"):
                return self._handle_site_image_upload(user, int(upload_parts[2]))

            actor = self._actor_label(user) if user else "Человек"
            uid = user["id"] if user else None
            body = self._read_json_body()
            api_parts = path.strip("/").split("/")
            if "site_id" in body:
                require_site_access(user, _parse_site_id(body["site_id"]))
            if len(api_parts) >= 3 and api_parts[1] == "sites" and api_parts[2].isdigit():
                require_site_access(user, int(api_parts[2]))
            if user and len(api_parts) >= 3 and api_parts[1] == "tasks" and api_parts[2].isdigit():
                task = get_task_detail(int(api_parts[2]), user_id=user["id"])
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                require_site_access(user, task["site_id"])

            # Подключить новый сайт
            if path == "/api/sites":
                name = str(body.get("name", "")).strip()
                domain = str(body.get("domain", "")).strip()
                if not name:
                    return self._send_json({"error": "Укажите название сайта."}, 400)
                if len(name) > 120:
                    return self._send_json({"error": "Название сайта не должно превышать 120 символов."}, 400)
                if len(domain) > 120:
                    return self._send_json({"error": "Домен сайта не должен превышать 120 символов."}, 400)
                repo_url = str(body.get("repository_url", "")).strip()
                if repo_url:
                    token = str(body.get("repository_token", ""))
                    if is_demo_user(user) and token:
                        return self._send_json({"error": "Для закрытого репозитория войдите в личный аккаунт: демо общее для посетителей."}, 403)
                    temp, repo = prepare_import(repo_url, body.get("branch", ""), body.get("site_path", ""), token)
                    site = None
                    try:
                        site = create_site(name=name, domain=domain, owner_user_id=uid)
                        install_import(site["slug"], temp, repo, uid)
                    except Exception:
                        if site:
                            conn = get_conn()
                            try:
                                with conn:
                                    conn.execute("DELETE FROM sites WHERE id = ?", (site["id"],))
                            finally:
                                conn.close()
                        if temp.exists():
                            remove_import(temp)
                        raise
                    site["repository"] = {
                        "url": repo["url"],
                        "branch": repo["branch"],
                        "site_path": repo["site_path"],
                        "auto_detected_path": bool(repo.get("auto_detected_path")),
                    }
                else:
                    site = create_site(name=name, domain=domain, owner_user_id=uid)
                    create_starter_site_files(site["slug"], site["name"], site["domain"])
                site["allowed_files"] = get_site_allowed_files(site["slug"])
                add_site_audit(
                    site["id"],
                    "site_created",
                    actor,
                    f"Подключён новый сайт «{site['name']}» ({site['domain'] or site['slug']}).",
                    user_id=uid,
                )
                return self._send_json(site, 201)

            # Управление версиями и форками сайта: /api/sites/<id>/(fork|checkout|merge-fork|restore)
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "sites" and parts[2].isdigit():
                site_id_int = int(parts[2])
                site_obj = get_site(site_id_int)
                if not site_obj:
                    return self._send_json({"error": "Сайт не найден"}, 404)
                slug = site_obj["slug"]
                s_action = parts[3]
                if s_action == "sync":
                    repo = repository_metadata(slug)
                    if not repo or repo.get("owner_user_id") != uid:
                        return self._send_json({"error": "Репозиторий не найден."}, 404)
                    if any(task["status"] == "in_progress" for task in list_tasks(site_id=site_id_int)):
                        return self._send_json({"error": "Дождитесь завершения работы агента."}, 409)
                    result = sync(slug, str(body.get("repository_token", "")))
                    _invalidate_git_cache(slug)
                    add_site_audit(site_id_int, "repository_synced", actor,
                                   f"Рабочая копия обновлена из ветки «{repo['branch']}».",
                                   {"commit": result["commit"], "branch": repo["branch"]}, user_id=uid)
                    return self._send_json(result)
                if s_action == "publish":
                    repo = repository_metadata(slug)
                    if not repo or repo.get("owner_user_id") != uid:
                        return self._send_json({"error": "Репозиторий не найден."}, 404)
                    if any(task["status"] == "in_progress" for task in list_tasks(site_id=site_id_int)):
                        return self._send_json({"error": "Дождитесь завершения работы агента."}, 409)
                    publish_current = bool(body.get("publish_current_branch", False))
                    result = publish(slug, str(body.get("repository_token", "")), publish_current_branch=publish_current)
                    published_branch = result.get("branch") or repo["branch"]
                    add_site_audit(site_id_int, "repository_published", actor,
                                   f"Версия сайта отправлена в ветку «{published_branch}».",
                                   {"commit": result["commit"], "branch": published_branch}, user_id=uid)
                    return self._send_json(result)
                if s_action == "suggestions":
                    if default_agent_mode() != "api":
                        return self._send_json({"error": "Для подсказок нужен локальный Qwen."}, 409)
                    force_refresh = bool(body.get("force", False))
                    site_tasks = list_tasks(site_id=site_id_int)
                    ws_files = read_workspace_files(site_slug=slug)
                    fp = _suggestions_fingerprint(site_tasks, ws_files)
                    if not force_refresh:
                        with _SUGGESTIONS_CACHE_LOCK:
                            hit = _SUGGESTIONS_CACHE.get(site_id_int)
                        if hit and hit.get("fingerprint") == fp:
                            return self._send_json({
                                "suggestions": hit["suggestions"],
                                "cached": True,
                                "fingerprint": fp,
                                "generated_at": hit["generated_at"],
                            })
                    findings = site_suggestions(load_env_config(), site_tasks, ws_files)
                    gen_ts = int(time.time())
                    with _SUGGESTIONS_CACHE_LOCK:
                        _SUGGESTIONS_CACHE[site_id_int] = {
                            "fingerprint": fp,
                            "suggestions": findings,
                            "generated_at": gen_ts,
                        }
                    return self._send_json({
                        "suggestions": findings,
                        "cached": False,
                        "fingerprint": fp,
                        "generated_at": gen_ts,
                    })
                if s_action == "fork":
                    fork_name = str(body.get("name", "experiment")).strip()
                    base_ref = str(body.get("base_ref", "HEAD")).strip()
                    tree, created_branch = create_fork_branch(slug, fork_name, base_ref)
                    _invalidate_git_cache(slug)
                    add_site_audit(
                        site_id_int,
                        "version_fork",
                        actor,
                        f"Создана ветка-форк «{created_branch}» от версии {base_ref or 'HEAD'}.",
                        {"branch": created_branch, "base_ref": base_ref or "HEAD"},
                        user_id=uid,
                    )
                    return self._send_json({"ok": True, "branch": created_branch, "version_tree": tree})
                if s_action == "checkout":
                    branch = str(body.get("branch", "main")).strip()
                    tree = switch_branch(slug, branch)
                    _invalidate_git_cache(slug)
                    add_site_audit(
                        site_id_int,
                        "version_checkout",
                        actor,
                        f"Выполнено переключение на ветку «{branch}».",
                        {"branch": branch},
                        user_id=uid,
                    )
                    return self._send_json({"ok": True, "version_tree": tree})
                if s_action == "merge-fork":
                    fork_branch = str(body.get("branch", "")).strip()
                    tree = merge_fork_to_main(slug, fork_branch, author_name=actor)
                    _invalidate_git_cache(slug)
                    add_site_audit(
                        site_id_int,
                        "version_merge",
                        actor,
                        f"Ветка «{fork_branch}» влита в main.",
                        {"branch": fork_branch},
                        user_id=uid,
                    )
                    return self._send_json({"ok": True, "version_tree": tree})
                if s_action == "restore":
                    commit_hash = str(body.get("commit_hash", "")).strip()
                    if not commit_hash:
                        return self._send_json({"error": "Укажите хэш версии для восстановления."}, 400)
                    tree, meta = restore_commit_version(slug, commit_hash, author_name=actor)
                    _invalidate_git_cache(slug)
                    if meta.get("already_current"):
                        return self._send_json(
                            {
                                "ok": True,
                                "already_current": True,
                                "message": "Текущая версия сайта уже совпадает с выбранной.",
                                "restored_to": meta.get("restored_to", commit_hash),
                                "new_head": meta.get("new_head", ""),
                                "rolled_back_tasks": [],
                                "version_tree": tree,
                            }
                        )
                    # Синхронизируем статусы принятых задач: задачи, чьи коммиты не входят в восстановленную версию, переводим в rolled_back
                    rolled_back_ids = []
                    for t_item in list_tasks(site_id=site_id_int, include_details=False):
                        if t_item.get("status") == "accepted":
                            t_hash = str(t_item.get("accepted_commit_hash") or "").strip()
                            if t_hash and not is_commit_ancestor(slug, t_hash, commit_hash):
                                update_task_fields(t_item["id"], {"status": "rolled_back"})
                                add_audit(
                                    t_item["id"],
                                    "task_rolled_back",
                                    actor,
                                    f"Правка снята при восстановлении версии {meta.get('restored_to', commit_hash)} (новый коммит {meta.get('new_head', '')}).",
                                    user_id=uid,
                                )
                                rolled_back_ids.append(t_item["id"])
                    rb_note = f" Снято принятых задач: {len(rolled_back_ids)}." if rolled_back_ids else ""
                    add_site_audit(
                        site_id_int,
                        "version_restore",
                        actor,
                        f"Восстановлена версия сайта {meta.get('restored_to', commit_hash)} (новый коммит {meta.get('new_head', '')}).{rb_note}",
                        {
                            "commit_hash": meta.get("restored_to", commit_hash),
                            "new_head": meta.get("new_head", ""),
                            "rolled_back_tasks": rolled_back_ids,
                        },
                        user_id=uid,
                    )
                    return self._send_json(
                        {
                            "ok": True,
                            "already_current": False,
                            "restored_to": meta.get("restored_to", commit_hash),
                            "new_head": meta.get("new_head", ""),
                            "rolled_back_tasks": rolled_back_ids,
                            "version_tree": tree,
                        }
                    )

            # Создать новое сообщение в выбранном сайте
            if path == "/api/tasks":
                msg = str(body.get("source_message", "")).strip()
                site_id = _parse_site_id(body.get("site_id", 1), default=1)
                if not msg:
                    return self._send_json({"error": "Введите текст сообщения заказчика."}, 400)
                if not require_site_access(user, site_id):
                    return self._send_json({"error": "Указанный сайт не найден."}, 404)
                tid = create_custom_task(msg, site_id=site_id, actor=actor, user_id=uid)
                if body.get("from_constructor") or msg.startswith("Конструктор сайтов:"):
                    add_audit(
                        tid,
                        "constructor_task_sent",
                        actor,
                        f"Правки из конструктора отправлены как задача #{tid}.",
                        user_id=uid,
                    )
                task = get_task_detail(tid)
                task["gate"] = evaluate_handover_gate(task)
                return self._send_json(task, 201)

            # Конструктор сайтов: подсказки, чат с ИИ и логирование
            if path == "/api/constructor/hint":
                res = generate_hints(body, api_override=body.get("api_config"))
                return self._send_json(res, 200 if res.get("ok") else 400)

            if path == "/api/constructor/chat":
                site_id = _parse_site_id(body.get("site_id", 1), default=1)
                msg_text = str(body.get("message", "") or body.get("question", "")).strip()
                started_at = time.monotonic()
                res = handle_constructor_chat(body, api_override=body.get("api_config"))
                if res.get("ok") and msg_text:
                    res["response_ms"] = round((time.monotonic() - started_at) * 1000)
                    via = "шаблон" if res.get("used_fallback") else "ИИ"
                    intent = res.get("intent", "question")
                    add_site_audit(
                        site_id,
                        f"constructor_chat_{intent}",
                        actor,
                        f"Чат конструктора ({intent}, {via}): «{msg_text[:140]}».",
                        user_id=uid,
                    )
                return self._send_json(res, 200 if res.get("ok") else 400)

            if path == "/api/constructor/log-hint":
                site_id = _parse_site_id(body.get("site_id", 1), default=1)
                title = str(body.get("title", "")).strip() or "Подсказка"
                selector = str(body.get("selector", "")).strip()
                msg_text = f"Применена подсказка конструктора: «{title[:120]}»" + (f" ({selector})" if selector else "")
                add_site_audit(site_id, "constructor_hint_applied", actor, msg_text, user_id=uid)
                return self._send_json({"ok": True})

            # Сброс демо (требует текстового подтверждения и пишется в журнал)
            if path == "/api/demo/reset":
                return self._send_json({"error": "Общий сброс отключён: он затронул бы сайты других пользователей."}, 403)

            # Операции над конкретной задачей /api/tasks/<id>/<action>
            if len(parts) >= 4 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
                task_id = int(parts[2])
                action = parts[3]
                task = get_task_detail(task_id)
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                slug = task.get("site_slug", PRIMARY_SITE_SLUG)

                if action == "answer":
                    if task["status"] not in ("draft", "confirmed"):
                        return self._send_json(
                            {"error": f"Ответы на вопросы доступны только для черновика или подтверждённой задачи (сейчас: «{task['status']}»)."},
                            409,
                        )
                    submitted = body.get("answers")
                    if submitted is None:
                        submitted = [{"question": body.get("question"), "answer": body.get("answer")}]
                    if (not isinstance(submitted, list) or not submitted or len(submitted) > 10
                            or any(not isinstance(item, dict)
                                   or item.get("question") not in task["unresolved_critical_questions"]
                                   or not isinstance(item.get("answer"), str)
                                   or not item["answer"].strip() for item in submitted)
                            or len({item["question"] for item in submitted}) != len(submitted)):
                        return self._send_json({"error": "Выберите открытый вопрос и введите ответ."}, 400)
                    record_task_question_answers(task_id, submitted, user_id=uid)
                    for item in submitted:
                        add_audit(task_id, "question_answered", actor,
                                  "Получен ответ на вопрос: " + item["question"],
                                  {"question": item["question"], "answer": item["answer"].strip()[:1600]}, user_id=uid)
                    task = get_task_detail(task_id)

                if action in ("clarify", "answer"):
                    if action == "clarify" and task["status"] not in ("draft", "confirmed"):
                        return self._send_json(
                            {"error": f"Уточнение доступно только для черновика или подтверждённой задачи (сейчас: «{task['status']}»)."},
                            409,
                        )
                    started_at = time.monotonic()
                    mode = body.get("mode", default_agent_mode())
                    if action == "answer" and mode == "demo":
                        answer = "\n".join(item["answer"].strip()[:1600] for item in submitted)
                        draft = {
                            "change": task["change"] + "\nУточнение заказчика: " + answer,
                            "unresolved_critical_questions": [
                                item for item in task["unresolved_critical_questions"]
                                if item not in {entry["question"] for entry in submitted}
                            ],
                        }
                        if (task.get("title") or "").startswith(("Неясно", "Уточните")) and answer:
                            draft["title"] = answer.splitlines()[0][:80]
                    else:
                        draft = clarify_task(task, mode=mode, api_override=body.get("api_config"))
                    allowed_here = set(get_site_allowed_files(slug))
                    if draft.get("files"):
                        draft["files"] = [
                            f for f in draft["files"]
                            if f in allowed_here or is_safe_new_site_file(f)
                        ]
                    draft["human_confirmed"] = False
                    draft["status"] = "draft"
                    draft["in_chat"] = True
                    update_task_fields(task_id, draft)
                    unresolved_n = len(draft.get("unresolved_critical_questions") or [])
                    warn = draft.get("out_of_scope_warning") or ""
                    if warn:
                        msg = "Агент-уточнитель выявил выход за рамки песочницы/задачи!"
                        ev_type = "task_declined"
                    elif unresolved_n > 0:
                        if unresolved_n % 10 == 1 and unresolved_n % 100 != 11:
                            q_lbl = f"{unresolved_n} критический вопрос"
                        elif 2 <= unresolved_n % 10 <= 4 and not (12 <= unresolved_n % 100 <= 14):
                            q_lbl = f"{unresolved_n} критических вопроса"
                        else:
                            q_lbl = f"{unresolved_n} критических вопросов"
                        msg = f"Агент-уточнитель нашёл {q_lbl}, передача агенту заблокирована."
                        ev_type = "clarified"
                    else:
                        msg = "Агент-уточнитель заполнил черновик карточки. Требуется подтверждение человека."
                        ev_type = "card_updated"
                    updated = get_task_detail(task_id)
                    add_audit(
                        task_id,
                        ev_type,
                        "Агент-уточнитель",
                        msg,
                        details={
                            "card_snapshot": _card_snapshot(updated),
                            "response_ms": round((time.monotonic() - started_at) * 1000),
                        } if updated else None,
                        user_id=user["id"],
                    )
                    updated = get_task_detail(task_id)
                    updated["gate"] = evaluate_handover_gate(updated)
                    return self._send_json(updated)

                if action == "manual-prompt":
                    if task["status"] not in ("confirmed", "rejected"):
                        return self._send_json(
                            {"error": f"Нельзя сформировать промпт в статусе «{task['status']}»."},
                            409,
                        )
                    gate = evaluate_handover_gate(task)
                    if not gate["can_handover"]:
                        return self._send_json({"error": "Нельзя передать агенту: " + " ".join(gate["reasons"])}, 400)
                    last_comment = task["attempts"][-1].get("comment", "") if task["attempts"] else ""
                    sys_p, usr_p = build_editor_prompt(task, read_workspace_files(site_slug=slug), last_comment)
                    return self._send_json(
                        {
                            "prompt": f"=== SYSTEM ===\n{sys_p}\n\n=== USER ===\n{usr_p}",
                            "files_included": task.get("files") or get_site_allowed_files(slug),
                        }
                    )

                if action == "manual-submit":
                    if task["status"] not in ("confirmed", "rejected"):
                        return self._send_json(
                            {"error": f"Нельзя загрузить ручную правку в статусе «{task['status']}»."},
                            409,
                        )
                    gate = evaluate_handover_gate(task)
                    if not gate["can_handover"]:
                        return self._send_json({"error": "Нельзя передать агенту: " + " ".join(gate["reasons"])}, 400)
                    raw_text = str(body.get("raw_response", "")).strip()
                    fallback_file = (task.get("files") or ["index.html"])[0]
                    parsed_resp = _parse_editor_response(raw_text, fallback_filename=fallback_file)
                    proposed = parsed_resp.get("files", {})
                    summary = parsed_resp.get("summary", "Правка загружена через режим «Ручной агент».")
                    updated = _save_attempt_to_db(task, "manual", "Ручной агент (чат с ИИ)", summary, proposed, body)
                    return self._send_json(updated)

                if action == "stop":
                    with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
                        task = get_task_detail(task_id)
                        if not task:
                            return self._send_json({"error": "Задача не найдена."}, 404)
                        was_running = task["status"] == "in_progress"
                        if was_running:
                            _cancel_agent_job(task_id)
                            update_task_fields(task_id, {"status": "confirmed"})
                            _set_agent_job(
                                task_id, status="stopped", stage="Агент остановлен пользователем",
                                error="", finished_at=time.time(), **_QUEUE_CLEARED,
                            )
                            add_audit(
                                task_id, "agent_stopped", actor,
                                "Агент остановлен пользователем. Сайт не изменён.", user_id=uid,
                            )
                        fresh = get_task_detail(task_id)
                        fresh["gate"] = evaluate_handover_gate(fresh)
                        self._attach_agent_job(fresh)
                        fresh["stopped"] = was_running
                        return self._send_json(fresh)

                if action == "run-agent":
                    with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
                        task = get_task_detail(task_id)
                        if not task:
                            return self._send_json({"error": "Задача не найдена."}, 404)
                        if task["status"] == "in_progress" and body.get("async"):
                            return self._send_json(self._attach_agent_job(task), 202)
                        if task["status"] == "in_progress" or task_id in _AGENT_ACTIVE_RUNS:
                            # Синхронный повторный запуск поверх текущей работы запрещён.
                            return self._send_json(
                                {
                                    "error": "Агент уже работает над этой задачей. Дождитесь завершения или нажмите «Остановить».",
                                    "already_running": True,
                                },
                                409,
                            )
                        if task["status"] not in ("confirmed", "rejected"):
                            return self._send_json(
                                {"error": f"Запуск агента сейчас недоступен. Статус задачи: «{task['status']}»."},
                                409,
                            )
                        gate = evaluate_handover_gate(task)
                        if not gate["can_handover"]:
                            return self._send_json({"error": "Передача агенту заблокирована: " + " ".join(gate["reasons"])}, 400)
                        prev_status = task["status"]
                        mode = body.get("mode", default_agent_mode())
                        simulate_error = bool(body.get("simulate_error", False))
                        rejection_comment = str(body.get("rejection_comment", "")).strip()
                        if not rejection_comment and task["attempts"] and task["attempts"][-1]["decision"] == "rejected":
                            rejection_comment = task["attempts"][-1].get("comment", "")
                        cancel_ev = _reserve_editor_run(task, mode, actor, uid)

                    if body.get("async"):
                        def _bg_worker():
                            try:
                                _execute_agent_job(
                                    task=task,
                                    prev_status=prev_status,
                                    mode=mode,
                                    simulate_error=simulate_error,
                                    rejection_comment=rejection_comment,
                                    body=body,
                                    actor=actor,
                                    uid=uid,
                                    cancel_ev=cancel_ev,
                                )
                            except Exception:
                                pass

                        t_worker = threading.Thread(target=_bg_worker, daemon=True)
                        t_worker.start()
                        fresh = get_task_detail(task_id)
                        fresh["gate"] = evaluate_handover_gate(fresh)
                        self._attach_agent_job(fresh)
                        return self._send_json(fresh, 202)

                    updated = _execute_agent_job(
                        task=task,
                        prev_status=prev_status,
                        mode=mode,
                        simulate_error=simulate_error,
                        rejection_comment=rejection_comment,
                        body=body,
                        actor=actor,
                        uid=uid,
                        cancel_ev=cancel_ev,
                    )
                    return self._send_json(updated, 200)

                if action == "attempts" and len(parts) == 6 and parts[4].isdigit():
                    att_num = int(parts[4])
                    sub_action = parts[5]

                    if sub_action == "accept":
                        with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
                            task = get_task_detail(task_id)
                            if not task:
                                return self._send_json({"error": "Задача не найдена."}, 404)
                            _ensure_transition(task["status"], "accepted")
                            if not evaluate_handover_gate(task)["can_handover"]:
                                return self._send_json({"error": "Принять можно только готовую попытку подтверждённой задачи."}, 409)
                            att = get_attempt(task_id, att_num)
                            if not att:
                                return self._send_json({"error": "Попытка не найдена"}, 404)
                            if att.get("decision") != "pending" or att_num != task["attempts"][-1]["number"]:
                                return self._send_json(
                                    {"error": f"Попытка #{att_num} уже обработана (статус: {att.get('decision')})."},
                                    409,
                                )
                            baseline = next((
                                item["details"].get("base_hashes", {}) for item in task["audit_log"]
                                if item["event_type"] == "attempt_ready" and item["details"].get("attempt") == att_num
                            ), {})
                            working = read_workspace_files(site_slug=slug) if baseline else {}
                            if any(_file_digest(working.get(name)) != digest for name, digest in baseline.items()):
                                return self._send_json({"error": "После предпросмотра рабочий сайт уже изменился. Подготовьте новую попытку."}, 409)
                            declared_files = [str(f).strip() for f in (task.get("files") or []) if str(f).strip()]
                            att_out_of_scope = [str(f).strip() for f in (att.get("out_of_scope_files") or []) if str(f).strip()]
                            if declared_files:
                                declared_set = set(declared_files)
                                changed_in_att = [str(f).strip() for f in (att.get("changed_files") or []) if str(f).strip()]
                                extra_files = list(dict.fromkeys([
                                    *att_out_of_scope,
                                    *(f for f in changed_in_att if f not in declared_set),
                                ]))
                            else:
                                extra_files = []
                            if extra_files and not bool(body.get("confirm_extra_files")):
                                return self._send_json(
                                    {
                                        "error": f"Правка затрагивает файлы вне карточки задачи ({', '.join(extra_files)}). Требуется отдельное подтверждение.",
                                        "needs_extra_files_confirm": True,
                                        "extra_files": extra_files,
                                    },
                                    409,
                                )
                            failed_checks = [
                                item for item in att.get("auto_checks", [])
                                if item.get("status") == "fail"
                                and item.get("id", "").startswith(("css_structure", "js_syntax", "price_integrity:", "preserve_cards:", "menu_link:"))
                            ]
                            if failed_checks:
                                return self._send_json({"error": failed_checks[0]["detail"]}, 422)
                            proposed = get_attempt_proposed_files(task_id, att_num)
                            if not proposed:
                                return self._send_json({"error": "Файлы попытки не найдены"}, 404)
                            commit_hash, before_snap = commit_accepted_change(
                                task_id, task["title"], proposed, site_slug=slug, author_name=actor
                            )
                            update_attempt_decision(task_id, att_num, "accepted", body.get("comment", ""))
                            mark_attempt_files_applied(task_id, att_num, before_snapshot=before_snap)
                            update_task_fields(
                                task_id,
                                {
                                    "status": "accepted",
                                    "accepted_commit_hash": commit_hash,
                                    "before_snapshot": before_snap,
                                },
                            )
                            _invalidate_git_cache(slug)
                            extra_note = (
                                f" Подтверждены файлы вне карточки: {', '.join(extra_files)}."
                                if extra_files
                                else ""
                            )
                            add_audit(
                                task_id,
                                "attempt_accepted",
                                actor,
                                f"Попытка #{att_num} ПРИНЯТА и применена к сайту (git commit {commit_hash}).{extra_note}",
                                {"confirmed_extra_files": extra_files} if extra_files else None,
                                user_id=uid,
                            )
                            updated = get_task_detail(task_id)
                            updated["gate"] = evaluate_handover_gate(updated)
                            return self._send_json(updated)

                    if sub_action == "reject":
                        comment = str(body.get("comment", "")).strip()
                        rerun_requested = bool(body.get("rerun", True))
                        with _TASK_ACTION_LOCKS[task_id % len(_TASK_ACTION_LOCKS)]:
                            task = get_task_detail(task_id)
                            if not task:
                                return self._send_json({"error": "Задача не найдена."}, 404)
                            att = get_attempt(task_id, att_num)
                            if not att:
                                return self._send_json({"error": f"Попытка #{att_num} не найдена."}, 404)
                            if att["decision"] == "rejected":
                                task["gate"] = evaluate_handover_gate(task)
                                return self._send_json(self._attach_agent_job(task))
                            if att["decision"] != "pending" or att_num != task["attempts"][-1]["number"]:
                                return self._send_json({"error": "Эта попытка уже закрыта. Откройте актуальную попытку."}, 409)
                            _ensure_transition(task["status"], "rejected")
                            if rerun_requested and not comment:
                                return self._send_json({"error": "Напишите комментарий, что нужно исправить агенту."}, 400)
                            if rerun_requested and not evaluate_handover_gate(task)["can_handover"]:
                                return self._send_json({"error": "Подтвердите карточку задачи перед повторным запуском."}, 400)
                            update_attempt_decision(task_id, att_num, "rejected", comment)
                            update_task_fields(task_id, {"status": "rejected"})
                            add_audit(
                                task_id, "attempt_rejected", actor,
                                f"Попытка #{att_num} отклонена с комментарием: «{comment}»." if comment
                                else f"Попытка #{att_num} отклонена без комментария.",
                                user_id=uid,
                            )
                            fresh_task = get_task_detail(task_id)
                            if rerun_requested:
                                mode = body.get("mode", default_agent_mode())
                                cancel_ev = _reserve_editor_run(fresh_task, mode, actor, uid)

                        if rerun_requested:
                            updated = _execute_agent_job(
                                task=fresh_task, prev_status="rejected", mode=mode,
                                simulate_error=False, rejection_comment=comment,
                                body=body, actor=actor, uid=uid, cancel_ev=cancel_ev,
                            )
                            return self._send_json(updated)

                        fresh_task["gate"] = evaluate_handover_gate(fresh_task)
                        return self._send_json(fresh_task)

                if action == "rollback":
                    if task["status"] == "rolled_back":
                        return self._send_json({"error": "Эта правка уже откачена."}, 409)
                    _ensure_transition(task["status"], "rolled_back")
                    commit_hash, before_snap = get_task_rollback_data(task_id)
                    # Безопасный git revert: если более новые правки не пересекаются, откат проходит чисто; при конфликте вернёт 409 без потери чужих правок
                    revert_hash = rollback_task_change(
                        task_id, task["title"], commit_hash, before_snap, site_slug=slug, author_name=actor
                    )
                    update_task_fields(task_id, {"status": "rolled_back"})
                    mark_task_attempt_files_rolled_back(task_id)
                    _invalidate_git_cache(slug)
                    add_audit(
                        task_id,
                        "task_rolled_back",
                        actor,
                        f"Принятая правка ОТКАЧЕНА. Сайт восстановлен (git commit {revert_hash}).",
                        user_id=uid,
                    )
                    updated = get_task_detail(task_id)
                    updated["gate"] = evaluate_handover_gate(updated)
                    return self._send_json(updated)

        except _HttpError as e:
            return self._send_json({"error": e.message, **e.extra}, e.status)
        except GitOpError as e:
            return self._send_json({"error": e.message, "conflicts": e.conflicts}, e.status)
        except RepositoryError as e:
            return self._send_json(e.to_dict(), e.status)
        except AgentError as e:
            return self._send_json({"error": str(e)}, 422)
        except SandboxViolation as e:
            return self._send_json({"error": f"Блокировка песочницы: {e}"}, 400)
        except ValueError as e:
            return self._send_json({"error": str(e)}, 400)
        except Exception:
            return self._send_internal_error()

        self.send_error(404, "Not found")



def main():
    ensure_workspace_initialized(PRIMARY_SITE_SLUG)
    seed_preset_messages()
    preload_model_async()
    env_cfg = load_env_config()
    port = int(os.environ.get("PORT") or env_cfg.get("PORT") or "8000")
    # По умолчанию сервер слушает только локальный интерфейс; HOST=0.0.0.0 нужен для запуска в Docker
    host = (os.environ.get("HOST") or "127.0.0.1").strip() or "127.0.0.1"

    class _AppServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = _AppServer((host, port), AppHandler)
    print(f"Notamedia AI Guard prototype running at http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
