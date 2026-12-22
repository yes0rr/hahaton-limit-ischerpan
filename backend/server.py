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

from backend.auth import (
    SESSION_TTL_SECONDS,
    build_clear_session_cookie,
    build_session_cookie,
    check_login_rate_limit,
    clear_login_failures,
    generate_session_token,
    hash_password,
    hash_session_token,
    normalize_email,
    parse_session_cookie,
    record_login_failure,
    validate_email,
    validate_name,
    validate_password,
    verify_password,
)
from backend.checks import evaluate_handover_gate, run_auto_checks
from backend.db import (
    add_audit,
    compute_stats,
    create_custom_task,
    create_session,
    create_site,
    create_user,
    delete_session,
    get_session_user,
    get_user_by_email,
    get_attempt_proposed_files,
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
    load_env_config,
    run_editor_agent,
    run_reviewer_agent,
)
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
MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MB


class _BadRequestError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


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

    def _is_https_request(self) -> bool:
        proto = self.headers.get("X-Forwarded-Proto", "")
        if proto:
            first = proto.split(",")[0].strip().lower()
            return first == "https"
        return False

    def _get_client_ip(self) -> str:
        xff = self.headers.get("X-Forwarded-For", "")
        if xff:
            return xff.split(",")[0].strip()
        if self.client_address:
            return str(self.client_address[0])
        return "unknown"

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

    @staticmethod
    def _public_user(user: dict) -> dict:
        return {"id": user["id"], "name": user["name"], "email": user["email"]}

    @staticmethod
    def _actor_label(user: dict) -> str:
        return f"{user['name']} ({user['email']})"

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
            raise _BadRequestError("Некорректный заголовок Content-Length.", 400)
        if length < 0:
            raise _BadRequestError("Некорректный размер запроса.", 400)
        if length > MAX_BODY_BYTES:
            raise _BadRequestError("Размер тела запроса превышает 2 МБ.", 413)
        if length == 0:
            return {}
        raw_bytes = self.rfile.read(length)
        try:
            raw = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise _BadRequestError("Тело запроса должно быть в кодировке UTF-8.", 400)
        if not raw.strip():
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            raise _BadRequestError("Некорректный JSON в теле запроса.", 400)
        if not isinstance(parsed, dict):
            raise _BadRequestError("Ожидался JSON-объект.", 400)
        return parsed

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

        # 2.5. Текущий пользователь
        if path == "/api/me":
            user = self._get_current_user()
            if not user:
                return self._send_json({"error": "Требуется вход в аккаунт."}, 401)
            return self._send_json({"user": self._public_user(user)})

        if path.startswith("/api/"):
            user = self._require_auth()
            if not user:
                return

        # 3. API: общее состояние (список сайтов + полные задачи выбранного сайта)
        if path == "/api/state":
            cfg = load_env_config()
            sites = list_sites()
            req_site_id = int(query["site_id"][0]) if "site_id" in query and query["site_id"][0].isdigit() else None
            active_site = next((s for s in sites if s["id"] == req_site_id), None) or (sites[0] if sites else None)
            sid = active_site["id"] if active_site else 1
            slug = active_site["slug"] if active_site else PRIMARY_SITE_SLUG

            tasks = list_tasks(site_id=sid, include_details=True)
            for t in tasks:
                t["gate"] = evaluate_handover_gate(t)

            return self._send_json(
                {
                    "sites": sites,
                    "active_site": active_site,
                    "tasks": tasks,
                    "stats": compute_stats(site_id=sid),
                    "git_log": get_git_log(site_slug=slug),
                    "version_tree": get_version_tree(site_slug=slug),
                    "allowed_files": get_site_allowed_files(slug),
                    "has_env_api_key": bool(cfg.get("LLM_API_KEY")),
                    "default_model": cfg.get("LLM_MODEL", "openai/gpt-4o-mini"),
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

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            user = self._require_auth()
            if not user:
                return
        else:
            user = None

        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
            task_id = int(parts[2])
            task = get_task_detail(task_id)
            if not task:
                return self._send_json({"error": "Задача не найдена"}, 404)
            try:
                body = self._read_json_body()
            except _BadRequestError as e:
                return self._send_json({"error": e.message}, e.status)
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

            actor = self._actor_label(user) if user else "Человек"
            uid = user["id"] if user else None
            if body.get("status") == "declined" and was_status != "declined":
                add_audit(
                    task_id,
                    "task_declined",
                    actor,
                    "Задача отклонена как выходящая за рамки / небезопасная.",
                    user_id=uid,
                )
            elif body.get("human_confirmed") and not was_confirmed:
                add_audit(
                    task_id,
                    "task_confirmed",
                    actor,
                    "Человек проверил и подтвердил карточку задачи.",
                    user_id=uid,
                )
            elif not (len(body) == 1 and "in_chat" in body):
                add_audit(task_id, "card_updated", actor, "Карточка задачи обновлена.", user_id=uid)

            updated = get_task_detail(task_id)
            updated["gate"] = evaluate_handover_gate(updated)
            return self._send_json(updated)

        self.send_error(404, "Not found")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        parts = path.strip("/").split("/")

        try:
            # Маршруты авторизации (доступны без сессии)
            if path == "/api/logout":
                raw_token = parse_session_cookie(self.headers.get("Cookie", ""))
                if raw_token:
                    delete_session(hash_session_token(raw_token))
                cookie = build_clear_session_cookie(secure=self._is_https_request())
                return self._send_json({"ok": True}, 200, extra_headers=[("Set-Cookie", cookie)])

            if path == "/api/register":
                body = self._read_json_body()
                ok_name, name_or_err = validate_name(body.get("name", ""))
                if not ok_name:
                    return self._send_json({"error": name_or_err}, 400)
                ok_email, email_or_err = validate_email(body.get("email", ""))
                if not ok_email:
                    return self._send_json({"error": email_or_err}, 400)
                ok_pass, pass_or_err = validate_password(body.get("password", ""))
                if not ok_pass:
                    return self._send_json({"error": pass_or_err}, 400)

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

            actor = self._actor_label(user) if user else "Человек"
            uid = user["id"] if user else None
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
                tid = create_custom_task(msg, site_id=site_id, actor=actor, user_id=uid)
                task = get_task_detail(tid)
                task["gate"] = evaluate_handover_gate(task)
                return self._send_json(task, 201)

            # Сброс демо
            if path == "/api/demo/reset":
                reset_demo_workspace()
                reset_db()
                return self._send_json({"ok": True, "message": "Демо сброшено в исходное состояние."})

            # Операции над конкретной задачей /api/tasks/<id>/<action>
            if len(parts) >= 4 and parts[0] == "api" and parts[1] == "tasks" and parts[2].isdigit():
                task_id = int(parts[2])
                action = parts[3]
                task = get_task_detail(task_id)
                if not task:
                    return self._send_json({"error": "Задача не найдена"}, 404)
                slug = task.get("site_slug", PRIMARY_SITE_SLUG)

                if action == "clarify":
                    mode = body.get("mode", "demo")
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

                    mode = body.get("mode", "demo")
                    simulate_error = bool(body.get("simulate_error", False))
                    rejection_comment = str(body.get("rejection_comment", "")).strip()
                    if not rejection_comment and task["attempts"]:
                        last_att = task["attempts"][-1]
                        if last_att["decision"] == "rejected":
                            rejection_comment = last_att.get("comment", "")

                    next_num = len(task["attempts"]) + 1
                    update_task_fields(task_id, {"status": "in_progress", "in_chat": True})
                    add_audit(task_id, "agent_started", f"{actor} -> Агент", f"Запущена попытка #{next_num} (режим: {mode}).", user_id=uid)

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
                    )

                if action == "attempts" and len(parts) == 6 and parts[4].isdigit():
                    att_num = int(parts[4])
                    sub_action = parts[5]

                    if sub_action == "accept":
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
                            actor,
                            f"Попытка #{att_num} ПРИНЯТА и применена к сайту (git commit {commit_hash}).",
                            user_id=uid,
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
                            actor,
                            f"Попытка #{att_num} ОТКЛОНЕНА с комментарием: «{comment}».",
                            user_id=uid,
                        )
                        if body.get("rerun", True):
                            fresh_task = get_task_detail(task_id)
                            mode = body.get("mode", "demo")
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
                        actor,
                        f"Принятая правка ОТКАЧЕНА. Сайт восстановлен (git commit {revert_hash}).",
                        user_id=uid,
                    )
                    updated = get_task_detail(task_id)
                    updated["gate"] = evaluate_handover_gate(updated)
                    return self._send_json(updated)

        except _BadRequestError as e:
            return self._send_json({"error": e.message}, e.status)
        except SandboxViolation as e:
            return self._send_json({"error": f"Блокировка песочницы: {e}"}, 400)
        except Exception as e:
            return self._send_json({"error": str(e)}, 500)

        self.send_error(404, "Not found")

    def _save_attempt_response(self, task, mode, model_name, summary, proposed_files, body):
        task_id = task["id"]
        slug = task.get("site_slug", PRIMARY_SITE_SLUG)
        next_num = len(task["attempts"]) + 1
        ws_files = read_workspace_files(site_slug=slug)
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
            {"changed_files": staged["changed_files"], "out_of_scope_files": staged["out_of_scope_files"]},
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
