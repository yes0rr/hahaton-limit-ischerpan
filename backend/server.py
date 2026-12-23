import hashlib
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.checks import evaluate_handover_gate, run_auto_checks
from backend.db import (
    add_audit,
    compute_stats,
    create_custom_task,
    create_site,
    get_attempt_proposed_files,
    get_conn,
    get_site,
    get_task_detail,
    get_task_rollback_data,
    insert_attempt,
    list_sites,
    list_tasks,
    reset_db,
    seed_preset_messages,
    update_attempt_decision,
    update_task_fields,
)
from backend.git_ops import (
    commit_accepted_change,
    create_fork_branch,
    create_starter_site_files,
    ensure_workspace_initialized,
    get_git_log,
    get_version_tree,
    merge_fork_to_main,
    reset_demo_workspace,
    restore_commit_version,
    rollback_task_change,
    switch_branch,
)
from backend.llm_service import (
    _extract_json_block,
    _parse_editor_response,
    build_editor_prompt,
    clarify_task,
    default_agent_mode,
    load_env_config,
    run_editor_agent,
    run_reviewer_agent,
)
from backend.ollama_agent import AgentError
from backend.site_advice import site_suggestions
from backend.sandbox import (
    ALLOWED_FILES,
    PRIMARY_SITE_SLUG,
    SITE_STAGING_DIR,
    SITE_WORKSPACE_DIR,
    SandboxViolation,
    get_site_allowed_files,
    get_site_workspace_dir,
    materialize_staging,
    read_workspace_files,
)

FRONTEND_DIR = ROOT_DIR / "frontend"


def _file_digest(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def visible_sites():
    conn = get_conn()
    try:
        with conn:
            conn.execute("CREATE TABLE IF NOT EXISTS archived_sites (site_id INTEGER PRIMARY KEY)")
            archived = {row[0] for row in conn.execute("SELECT site_id FROM archived_sites").fetchall()}
    finally:
        conn.close()
    return [site for site in list_sites() if site["id"] not in archived]


class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, data: dict, status: int = 200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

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
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        # 1. Мульти-сайтовая раздача live & staging: /site/s/<slug>/live/<file> и /site/s/<slug>/staging/<tid>/<att>/<file>
        if path.startswith("/site/s/"):
            parts = path[len("/site/s/") :].split("/")
            if len(parts) >= 3 and parts[1] == "live":
                slug, fname = parts[0], parts[2]
                if fname in get_site_allowed_files(slug):
                    return self._send_file(get_site_workspace_dir(slug) / fname)
                return self.send_error(403, "Forbidden by sandbox")
            if len(parts) == 5 and parts[1] == "staging" and parts[2].isdigit() and parts[3].isdigit():
                slug, tid, att, fname = parts[0], parts[2], parts[3], parts[4]
                if fname in get_site_allowed_files(slug):
                    return self._send_file(SITE_STAGING_DIR / f"task_{tid}" / f"attempt_{att}" / fname)
                return self.send_error(403, "Forbidden by sandbox")

        # 2. Обратная совместимость для основного сайта: /site/live/<file> и /site/staging/<tid>/<att>/<file>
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
                return self._send_file(SITE_STAGING_DIR / f"task_{parts[0]}" / f"attempt_{parts[1]}" / parts[2])
            return self.send_error(404, "Staging file not found")

        # 3. API: общее состояние (список сайтов + полные задачи выбранного сайта)
        if path == "/api/state":
            cfg = load_env_config()
            sites = visible_sites()
            req_site_id = int(query["site_id"][0]) if "site_id" in query and query["site_id"][0].isdigit() else None
            active_site = next((s for s in sites if s["id"] == req_site_id), None) or (sites[0] if sites else None)
            sid = active_site["id"] if active_site else 1
            slug = active_site["slug"] if active_site else PRIMARY_SITE_SLUG

            tasks = list_tasks(site_id=sid, include_details=True) if active_site else []
            for t in tasks:
                t["gate"] = evaluate_handover_gate(t)

            return self._send_json(
                {
                    "sites": sites,
                    "active_site": active_site,
                    "tasks": tasks,
                    "stats": compute_stats(site_id=sid) if active_site else {},
                    "git_log": get_git_log(site_slug=slug) if active_site else [],
                    "version_tree": get_version_tree(site_slug=slug) if active_site else None,
                    "allowed_files": get_site_allowed_files(slug) if active_site else [],
                    "has_env_api_key": bool(cfg.get("LLM_API_KEY")),
                    "default_model": cfg.get("LLM_MODEL", "openai/gpt-4o-mini"),
                    "default_agent_mode": default_agent_mode(),
                    "default_base_url": cfg.get("LLM_BASE_URL", "https://openrouter.ai/api/v1"),
                }
            )

        if path.startswith("/api/tasks/"):
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[2].isdigit():
                task = get_task_detail(int(parts[2]))
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                task["gate"] = evaluate_handover_gate(task)
                return self._send_json(task)

        if path == "/api/report":
            req_site_id = int(query["site_id"][0]) if "site_id" in query and query["site_id"][0].isdigit() else None
            site = get_site(req_site_id) if req_site_id else get_site(1)
            site_name = site["name"] if site else "Центр «Открытый город»"
            tasks = list_tasks(site_id=site["id"] if site else 1)
            accepted = [t for t in tasks if t["status"] == "accepted"]
            lines = [f"# Отчёт для заказчика — {site_name}\n"]
            if not accepted:
                lines.append("Пока нет принятых задач.")
            for i, t in enumerate(accepted, 1):
                checks = "\n".join(f"  - {c}" for c in t.get("acceptance_checks", []))
                lines.append(
                    f"## {i}. {t['source_message_id']} — {t['title']}\n"
                    f"- **Что просили:** «{t['source_message']}»\n"
                    f"- **Что сделано:** {t['change']} (файлы: {', '.join(t['files']) or '—'}, коммит `{t['accepted_commit_hash']}`)\n"
                    f"- **Как проверить:**\n{checks}\n"
                )
            return self._send_json({"markdown": "\n".join(lines), "accepted_count": len(accepted)})

        # 4. Фронтенд
        if path == "/" or path == "/index.html":
            return self._send_file(FRONTEND_DIR / "index.html")
        static_candidate = (FRONTEND_DIR / path.lstrip("/")).resolve()
        if str(static_candidate).startswith(str(FRONTEND_DIR.resolve())) and static_candidate.is_file():
            return self._send_file(static_candidate)

        self.send_error(404, "Not found")

    def do_DELETE(self):
        parts = urlparse(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in {"tasks", "sites"} or not parts[2].isdigit():
            return self.send_error(404, "Not found")
        if parts[1] == "sites":
            site_id = int(parts[2])
            if not any(site["id"] == site_id for site in visible_sites()):
                return self._send_json({"error": "Сайт не найден."}, 404)
            conn = get_conn()
            try:
                with conn:
                    running = conn.execute(
                        "SELECT id FROM tasks WHERE site_id = ? AND status = 'in_progress'", (site_id,)
                    ).fetchone()
                    if running:
                        return self._send_json({"error": "Дождитесь завершения работы агента на этом сайте."}, 409)
                    conn.execute(
                        "INSERT INTO archived_sites (site_id) VALUES (?) ON CONFLICT (site_id) DO NOTHING",
                        (site_id,),
                    )
            finally:
                conn.close()
            return self._send_json({"ok": True})
        task_id = int(parts[2])
        conn = get_conn()
        try:
            with conn:
                deleted = conn.execute(
                    "DELETE FROM tasks WHERE id = ? AND status != 'in_progress' RETURNING id",
                    (task_id,),
                ).fetchone()
                if deleted:
                    conn.execute("DELETE FROM attempts WHERE task_id = ?", (task_id,))
                    conn.execute("DELETE FROM audit_log WHERE task_id = ?", (task_id,))
        finally:
            conn.close()
        if not deleted:
            return self._send_json({"error": "Правка не найдена или агент сейчас над ней работает."}, 409)
        return self._send_json({"ok": True})

    def do_PUT(self):
        parsed = urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
            task_id = int(parts[2])
            task = get_task_detail(task_id)
            if not task:
                return self._send_json({"error": "Задача не найдена"}, 404)
            body = self._read_json_body()
            body.pop("source_message", None)
            body.pop("source_message_id", None)

            was_confirmed = task["human_confirmed"]
            was_status = task["status"]

            update_task_fields(task_id, body)
            updated = get_task_detail(task_id)
            gate = evaluate_handover_gate(updated)

            if updated["status"] in ("draft", "confirmed"):
                new_status = "confirmed" if gate["can_handover"] else "draft"
                if new_status != updated["status"]:
                    update_task_fields(task_id, {"status": new_status})
                    updated = get_task_detail(task_id)

            if body.get("status") == "declined" and was_status != "declined":
                add_audit(task_id, "task_declined", "Человек", "Задача отклонена как выходящая за рамки / небезопасная.")
            elif body.get("human_confirmed") and not was_confirmed:
                add_audit(task_id, "task_confirmed", "Человек", "Человек проверил и подтвердил карточку задачи.")
            elif not (len(body) == 1 and "in_chat" in body):
                add_audit(task_id, "card_updated", "Человек", "Карточка задачи обновлена.")

            updated = get_task_detail(task_id)
            updated["gate"] = evaluate_handover_gate(updated)
            return self._send_json(updated)

        self.send_error(404, "Not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        parts = path.strip("/").split("/")

        try:
            body = self._read_json_body()

            # Подключить новый сайт
            if path == "/api/sites":
                name = str(body.get("name", "")).strip()
                domain = str(body.get("domain", "")).strip()
                if not name:
                    return self._send_json({"error": "Укажите название сайта."}, 400)
                site = create_site(name=name, domain=domain)
                create_starter_site_files(site["slug"], site["name"], site["domain"])
                site["allowed_files"] = get_site_allowed_files(site["slug"])
                return self._send_json(site, 201)

            # Управление версиями и форками сайта: /api/sites/<id>/(fork|checkout|merge-fork|restore)
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "sites" and parts[2].isdigit():
                site_obj = get_site(int(parts[2]))
                if not site_obj:
                    return self._send_json({"error": "Сайт не найден"}, 404)
                slug = site_obj["slug"]
                s_action = parts[3]
                if s_action == "suggestions":
                    if default_agent_mode() != "api":
                        return self._send_json({"error": "Для подсказок нужен локальный Qwen."}, 409)
                    findings = site_suggestions(load_env_config(), list_tasks(site_id=int(parts[2])), read_workspace_files(site_slug=slug))
                    return self._send_json({"suggestions": findings})
                if s_action == "fork":
                    fork_name = str(body.get("name", "experiment")).strip()
                    base_ref = str(body.get("base_ref", "HEAD")).strip()
                    tree = create_fork_branch(slug, fork_name, base_ref)
                    return self._send_json({"ok": True, "version_tree": tree})
                if s_action == "checkout":
                    branch = str(body.get("branch", "main")).strip()
                    tree = switch_branch(slug, branch)
                    return self._send_json({"ok": True, "version_tree": tree})
                if s_action == "merge-fork":
                    fork_branch = str(body.get("branch", "")).strip()
                    tree = merge_fork_to_main(slug, fork_branch)
                    return self._send_json({"ok": True, "version_tree": tree})
                if s_action == "restore":
                    commit_hash = str(body.get("commit_hash", "")).strip()
                    if not commit_hash:
                        return self._send_json({"error": "Укажите хэш версии для восстановления."}, 400)
                    tree = restore_commit_version(slug, commit_hash)
                    return self._send_json({"ok": True, "version_tree": tree})

            # Создать новое сообщение в выбранном сайте
            if path == "/api/tasks":
                msg = str(body.get("source_message", "")).strip()
                site_id = int(body.get("site_id", 1) or 1)
                if not msg:
                    return self._send_json({"error": "Введите текст сообщения заказчика."}, 400)
                tid = create_custom_task(msg, site_id=site_id)
                task = get_task_detail(tid)
                task["gate"] = evaluate_handover_gate(task)
                return self._send_json(task, 201)

            # Сброс демо
            if path == "/api/demo/reset":
                reset_demo_workspace()
                reset_db()
                conn = get_conn()
                try:
                    with conn:
                        conn.execute("CREATE TABLE IF NOT EXISTS archived_sites (site_id INTEGER PRIMARY KEY)")
                        conn.execute("DELETE FROM archived_sites")
                finally:
                    conn.close()
                return self._send_json({"ok": True, "message": "Демо сброшено в исходное состояние."})

            # Операции над конкретной задачей /api/tasks/<id>/<action>
            if len(parts) >= 4 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
                task_id = int(parts[2])
                action = parts[3]
                task = get_task_detail(task_id)
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                slug = task.get("site_slug", PRIMARY_SITE_SLUG)

                if action == "answer":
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
                    for item in submitted:
                        add_audit(task_id, "question_answered", "Человек",
                                  "Получен ответ на вопрос: " + item["question"],
                                  {"question": item["question"], "answer": item["answer"].strip()[:1600]})
                    task = get_task_detail(task_id)

                if action in ("clarify", "answer"):
                    mode = body.get("mode", default_agent_mode())
                    if action == "answer" and default_agent_mode() == "demo" and mode == "demo":
                        answer = "\n".join(item["answer"].strip()[:1600] for item in submitted)
                        draft = {
                            "change": task["change"] + "\nУточнение заказчика: " + answer,
                            "unresolved_critical_questions": [
                                item for item in task["unresolved_critical_questions"]
                                if item not in {entry["question"] for entry in submitted}
                            ],
                        }
                    else:
                        draft = clarify_task(task, mode=mode, api_override=body.get("api_config"))
                    # Убеждаемся, что предложенные файлы существуют в песочнице этого сайта
                    allowed_here = set(get_site_allowed_files(slug))
                    if draft.get("files"):
                        draft["files"] = [f for f in draft["files"] if f in allowed_here]
                    draft["human_confirmed"] = False
                    draft["status"] = "draft"
                    draft["in_chat"] = True
                    update_task_fields(task_id, draft)
                    unresolved_n = len(draft.get("unresolved_critical_questions") or [])
                    warn = draft.get("out_of_scope_warning") or ""
                    if warn:
                        msg = "Агент-уточнитель выявил выход за рамки песочницы/задачи!"
                    elif unresolved_n > 0:
                        msg = f"Агент-уточнитель нашёл {unresolved_n} критических вопросов — передача агенту заблокирована."
                    else:
                        msg = "Агент-уточнитель заполнил черновик карточки. Требуется подтверждение человека."
                    add_audit(task_id, "clarified", "Агент-уточнитель", msg)
                    updated = get_task_detail(task_id)
                    updated["gate"] = evaluate_handover_gate(updated)
                    return self._send_json(updated)

                if action == "manual-prompt":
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
                    gate = evaluate_handover_gate(task)
                    if not gate["can_handover"]:
                        return self._send_json({"error": "Нельзя передать агенту: " + " ".join(gate["reasons"])}, 400)
                    raw_text = str(body.get("raw_response", "")).strip()
                    fallback_file = (task.get("files") or ["index.html"])[0]
                    parsed_resp = _parse_editor_response(raw_text, fallback_filename=fallback_file)
                    proposed = parsed_resp.get("files", {})
                    summary = parsed_resp.get("summary", "Правка загружена через режим «Ручной агент».")
                    return self._save_attempt_response(task, "manual", "Ручной агент (чат с ИИ)", summary, proposed, body)

                if action == "run-agent":
                    gate = evaluate_handover_gate(task)
                    if not gate["can_handover"]:
                        return self._send_json({"error": "Передача агенту заблокирована: " + " ".join(gate["reasons"])}, 400)

                    mode = body.get("mode", default_agent_mode())
                    simulate_error = bool(body.get("simulate_error", False))
                    rejection_comment = str(body.get("rejection_comment", "")).strip()
                    if not rejection_comment and task["attempts"]:
                        last_att = task["attempts"][-1]
                        if last_att["decision"] == "rejected":
                            rejection_comment = last_att.get("comment", "")

                    next_num = len(task["attempts"]) + 1
                    update_task_fields(task_id, {"status": "in_progress", "in_chat": True})
                    add_audit(task_id, "agent_started", "Человек → Агент", f"Запущена попытка #{next_num} (режим: {mode}).")

                    try:
                        ws_files = read_workspace_files(site_slug=slug)
                        agent_res = run_editor_agent(
                            task=task,
                            workspace_files=ws_files,
                            mode=mode,
                            attempt_number=next_num,
                            rejection_comment=rejection_comment,
                            simulate_error=simulate_error,
                            api_override=body.get("api_config"),
                        )
                        return self._save_attempt_response(
                            task,
                            mode,
                            agent_res["model_name"],
                            agent_res["summary"],
                            agent_res["files"],
                            body,
                            model_input=ws_files,
                        )
                    except (AgentError, SandboxViolation, RuntimeError) as error:
                        update_task_fields(task_id, {"status": task["status"]})
                        add_audit(task_id, "agent_failed", "Агент", str(error))
                        raise

                if action == "attempts" and len(parts) == 6 and parts[4].isdigit():
                    att_num = int(parts[4])
                    sub_action = parts[5]

                    if sub_action == "accept":
                        attempt = next((item for item in task["attempts"] if item["number"] == att_num), None)
                        if (not attempt or attempt["decision"] != "pending" or task["status"] != "review"
                                or not evaluate_handover_gate(task)["can_handover"]):
                            return self._send_json({"error": "Принять можно только готовую попытку подтверждённой задачи."}, 409)
                        baseline = next((
                            item["details"].get("base_hashes", {}) for item in task["audit_log"]
                            if item["event_type"] == "attempt_ready" and item["details"].get("attempt") == att_num
                        ), {})
                        working = read_workspace_files(site_slug=slug) if baseline else {}
                        if any(_file_digest(working.get(name, "")) != digest for name, digest in baseline.items()):
                            return self._send_json({"error": "После предпросмотра рабочий сайт уже изменился. Подготовьте новую попытку."}, 409)
                        proposed = get_attempt_proposed_files(task_id, att_num)
                        if not proposed:
                            return self._send_json({"error": "Попытка не найдена"}, 404)
                        commit_hash, before_snap = commit_accepted_change(
                            task_id, task["title"], proposed, site_slug=slug
                        )
                        update_attempt_decision(task_id, att_num, "accepted", body.get("comment", ""))
                        update_task_fields(
                            task_id,
                            {
                                "status": "accepted",
                                "accepted_commit_hash": commit_hash,
                                "before_snapshot": before_snap,
                            },
                        )
                        add_audit(
                            task_id,
                            "attempt_accepted",
                            "Человек",
                            f"Попытка #{att_num} ПРИНЯТА и применена к сайту (git commit {commit_hash}).",
                        )
                        updated = get_task_detail(task_id)
                        updated["gate"] = evaluate_handover_gate(updated)
                        return self._send_json(updated)

                    if sub_action == "reject":
                        comment = str(body.get("comment", "")).strip()
                        if not comment:
                            return self._send_json({"error": "Напишите комментарий, что нужно исправить агенту."}, 400)
                        update_attempt_decision(task_id, att_num, "rejected", comment)
                        update_task_fields(task_id, {"status": "rejected"})
                        add_audit(
                            task_id,
                            "attempt_rejected",
                            "Человек",
                            f"Попытка #{att_num} ОТКЛОНЕНА с комментарием: «{comment}».",
                        )
                        if body.get("rerun", True):
                            fresh_task = get_task_detail(task_id)
                            mode = body.get("mode", default_agent_mode())
                            ws_files = read_workspace_files(site_slug=slug)
                            next_num = len(fresh_task["attempts"]) + 1
                            agent_res = run_editor_agent(
                                task=fresh_task,
                                workspace_files=ws_files,
                                mode=mode,
                                attempt_number=next_num,
                                rejection_comment=comment,
                                simulate_error=False,
                                api_override=body.get("api_config"),
                            )
                            return self._save_attempt_response(
                                fresh_task,
                                mode,
                                agent_res["model_name"],
                                agent_res["summary"],
                                agent_res["files"],
                                body,
                                model_input=ws_files,
                            )

                        updated = get_task_detail(task_id)
                        updated["gate"] = evaluate_handover_gate(updated)
                        return self._send_json(updated)

                if action == "rollback":
                    if task["status"] != "accepted":
                        return self._send_json({"error": "Откатить можно только принятую правку."}, 400)
                    commit_hash, before_snap = get_task_rollback_data(task_id)
                    vt = get_version_tree(site_slug=slug)
                    cur_head = vt.get("current_head", "")
                    if commit_hash and cur_head and commit_hash != cur_head and not body.get("force"):
                        return self._send_json(
                            {
                                "error": (
                                    f"Нельзя безопасно откатить старую правку ({commit_hash}): поверх неё уже "
                                    f"приняты более новые изменения (текущая версия: {cur_head}). "
                                    "Откройте «🌿 Дерево версий», чтобы явно выбрать нужную версию или создать форк."
                                )
                            },
                            409,
                        )
                    revert_hash = rollback_task_change(
                        task_id, task["title"], commit_hash, before_snap, site_slug=slug
                    )
                    update_task_fields(task_id, {"status": "rolled_back"})
                    add_audit(
                        task_id,
                        "task_rolled_back",
                        "Человек",
                        f"Принятая правка ОТКАЧЕНА. Сайт восстановлен (git commit {revert_hash}).",
                    )
                    updated = get_task_detail(task_id)
                    updated["gate"] = evaluate_handover_gate(updated)
                    return self._send_json(updated)

        except AgentError as e:
            return self._send_json({"error": str(e)}, 422)
        except SandboxViolation as e:
            return self._send_json({"error": f"Блокировка песочницы: {e}"}, 400)
        except Exception as e:
            return self._send_json({"error": str(e)}, 500)

        self.send_error(404, "Not found")

    def _save_attempt_response(self, task, mode, model_name, summary, proposed_files, body, model_input=None):
        task_id = task["id"]
        slug = task.get("site_slug", PRIMARY_SITE_SLUG)
        next_num = len(task["attempts"]) + 1
        ws_files = read_workspace_files(site_slug=slug)
        if model_input is not None and any(
            ws_files.get(name) != model_input.get(name) for name in proposed_files
        ):
            raise AgentError("Рабочий сайт изменился во время подготовки правки. Запустите агента ещё раз.")
        staged = materialize_staging(
            task_id, next_num, proposed_files, task.get("files") or [], site_slug=slug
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
        )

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
                "base_hashes": {name: _file_digest(ws_files.get(name, "")) for name in staged["changed_files"]},
            },
        )
        updated = get_task_detail(task_id)
        updated["gate"] = evaluate_handover_gate(updated)
        return self._send_json(updated)


def main():
    ensure_workspace_initialized(PRIMARY_SITE_SLUG)
    seed_preset_messages()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"Notamedia AI Guard prototype running at http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
