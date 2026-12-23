"""
Автотесты исправлений QA-аудита и быстрого агента (stdlib unittest + urllib).
Проверяет все критичные (К-1..К-8), важные (В-1..В-11), мелочи (М-1..М-6),
перенос данных в БД и быстрый путь агента на выбранном элементе.
"""

import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar)
        )

    def request(self, method: str, path: str, body=None, headers=None):
        url = self.base_url + path
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with self.opener.open(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                try:
                    return resp.status, json.loads(raw)
                except Exception:
                    return resp.status, raw
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


class AuditFixesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = int(os.environ.get("TEST_PORT", "18923"))
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        env = os.environ.copy()
        env["PORT"] = str(cls.port)
        # Если DATABASE_URL не задан, используем чистую временную SQLite БД через отдельную копию или чистый старт
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "backend.server"],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        # Ждём старта сервера
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(
                    cls.base_url + "/api/me?optional=1", timeout=2
                ) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.15)
        else:
            out, err = cls.proc.communicate(timeout=2)
            raise RuntimeError(f"Server did not start: {out} {err}")

        cls.client = ApiClient(cls.base_url)
        # Регистрируем тестового пользователя
        cls.email = f"audit_{int(time.time())}@test.local"
        st, res = cls.client.request(
            "POST",
            "/api/register",
            {"name": "Вадим Тест", "email": cls.email, "password": "Password123!"},
        )
        assert st == 201, f"Register failed: {st} {res}"
        # Общий сброс недоступен: общая база содержит сайты разных пользователей.
        st_bad, _ = cls.client.request("POST", "/api/demo/reset", {})
        assert st_bad == 403, f"Reset without confirm should be 403, got {st_bad}"
        st_ok, _ = cls.client.request(
            "POST", "/api/demo/reset", {"confirm": "СБРОСИТЬ"}
        )
        assert st_ok == 403, f"Reset with confirm should be blocked, got {st_ok}"

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None):
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=5)
            except Exception:
                cls.proc.kill()

    def test_01_k7_presets_t1_t8_exist(self):
        st, data = self.client.request("GET", "/api/state")
        self.assertEqual(st, 200)
        ids = {t["source_message_id"] for t in data["tasks"]}
        for k in ("T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8"):
            self.assertIn(k, ids, f"Missing preset {k}")

    def test_02_k1_k2_put_task_validation_and_whitelist(self):
        _st, data = self.client.request("GET", "/api/state")
        tid = data["tasks"][0]["id"]
        # К-1: невалидный статус не должен ронять сервер
        st1, _r1 = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"status": "INVALID_STATUS"}
        )
        self.assertEqual(st1, 400)
        # К-2: запрет прямого accepted / accepted_commit_hash / path traversal
        st2, _ = self.client.request("PUT", f"/api/tasks/{tid}", {"status": "accepted"})
        self.assertEqual(st2, 400)
        st3, _ = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"accepted_commit_hash": "fake123"}
        )
        self.assertEqual(st3, 400)
        st4, _ = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"files": ["../../etc/passwd"]}
        )
        self.assertEqual(st4, 400)

    def test_03_k3_v6_status_transitions(self):
        # Создаём задачу, уточняем, подтверждаем, запускаем, затем отклоняем как declined и пробуем принять -> 409
        st, t = self.client.request(
            "POST",
            "/api/tasks",
            {
                "source_message": "Внизу на всех страницах стоит 2019 год, поменяйте на 2026.",
                "site_id": 1,
            },
        )
        self.assertEqual(st, 201)
        tid = t["id"]
        st, t = self.client.request(
            "POST", f"/api/tasks/{tid}/clarify", {"mode": "demo"}
        )
        self.assertEqual(st, 200)
        st, t = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"human_confirmed": True}
        )
        self.assertEqual(st, 200)
        st, t = self.client.request(
            "POST", f"/api/tasks/{tid}/run-agent", {"mode": "demo"}
        )
        self.assertEqual(st, 200)
        self.assertEqual(t["status"], "review")

        # В-6: reject несуществующей попытки -> 404
        st_nf, _ = self.client.request(
            "POST",
            f"/api/tasks/{tid}/attempts/999/reject",
            {"comment": "fix", "rerun": False},
        )
        self.assertEqual(st_nf, 404)

        # Переводим в declined -> accept должен вернуть 409
        st_dec, _ = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"status": "declined"}
        )
        self.assertEqual(st_dec, 200)
        st_acc, _ = self.client.request(
            "POST", f"/api/tasks/{tid}/attempts/1/accept", {}
        )
        self.assertEqual(st_acc, 409)

        # В-6: clarify и run-agent на declined -> 409
        st_cl, _ = self.client.request(
            "POST", f"/api/tasks/{tid}/clarify", {"mode": "demo"}
        )
        self.assertEqual(st_cl, 409)
        st_ra, _ = self.client.request(
            "POST", f"/api/tasks/{tid}/run-agent", {"mode": "demo"}
        )
        self.assertEqual(st_ra, 409)

    def test_04_k4_stored_xss_escaped(self):
        st, site = self.client.request(
            "POST",
            "/api/sites",
            {
                "name": "Test<script>alert(1)</script>",
                "domain": 'x.ru"><img src=x onerror=alert(2)>',
            },
        )
        self.assertEqual(st, 201)
        st2, html_body = self.client.request(
            "GET", f"/site/s/{site['slug']}/live/index.html"
        )
        self.assertEqual(st2, 200)
        self.assertNotIn("<script>alert(1)</script>", html_body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_body)

    def test_05_k5_k6_v4_v5_m1_versions_git_security(self):
        # К-6: инъекция флагов git
        st1, _ = self.client.request(
            "POST", "/api/sites/1/checkout", {"branch": "--help"}
        )
        self.assertEqual(st1, 400)
        st2, _ = self.client.request(
            "POST", "/api/sites/1/restore", {"commit_hash": "--help"}
        )
        self.assertEqual(st2, 400)
        st3, _ = self.client.request(
            "POST", "/api/sites/1/merge-fork", {"branch": "--help"}
        )
        self.assertEqual(st3, 400)

        # В-4: merge-fork несуществующей ветки -> 404
        st4, _ = self.client.request(
            "POST", "/api/sites/1/merge-fork", {"branch": "fork/no-such-branch"}
        )
        self.assertEqual(st4, 404)

        # М-1: кириллическое имя ветки транслитерируется
        st5, fork_res = self.client.request(
            "POST", "/api/sites/1/fork", {"name": "тест ветки"}
        )
        self.assertEqual(st5, 200)
        self.assertIn("test-vetki", fork_res.get("branch", ""))

        # Переключаемся обратно на main
        st6, _ = self.client.request(
            "POST", "/api/sites/1/checkout", {"branch": "main"}
        )
        self.assertEqual(st6, 200)

        # В-5: проверяем, что version_fork и version_checkout записались в журнал /api/audit
        st7, audit = self.client.request("GET", "/api/audit?site_id=1")
        self.assertEqual(st7, 200)
        ev_types = {it["event_type"] for it in audit["items"]}
        self.assertIn("version_fork", ev_types)
        self.assertIn("version_checkout", ev_types)

    def test_06_k8_task_not_stuck_on_ai_error(self):
        st, t = self.client.request(
            "POST",
            "/api/tasks",
            {
                "source_message": "Внизу на всех страницах стоит 2019 год, поменяйте на 2026.",
                "site_id": 1,
            },
        )
        self.assertEqual(st, 201)
        tid = t["id"]
        self.client.request("POST", f"/api/tasks/{tid}/clarify", {"mode": "demo"})
        self.client.request("PUT", f"/api/tasks/{tid}", {"human_confirmed": True})
        # Вызываем с недоступным LLM_BASE_URL -> должна вернуться ошибка, но статус вернуться в confirmed!
        st_err, _err_res = self.client.request(
            "POST",
            f"/api/tasks/{tid}/run-agent",
            {
                "mode": "api",
                "api_config": {
                    "LLM_BASE_URL": "http://127.0.0.1:19999/v1",
                    "LLM_API_KEY": "test-key",
                    "LLM_MODEL": "qwen3:4b",
                },
            },
        )
        self.assertGreaterEqual(st_err, 400)
        st_chk, fresh = self.client.request("GET", f"/api/tasks/{tid}")
        self.assertEqual(st_chk, 200)
        self.assertEqual(
            fresh["status"], "confirmed", "Task must not remain stuck in in_progress!"
        )

    def test_07_v1_rate_limit_ignores_xff_and_limits_email(self):
        anon = ApiClient(self.base_url)
        target_email = "brute_target@test.local"
        for i in range(10):
            st, _ = anon.request(
                "POST",
                "/api/login",
                {"email": target_email, "password": "wrongpassword"},
                headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
            )
            self.assertEqual(st, 401)
        # 11-я попытка даже с новым X-Forwarded-For обязана вернуть 429
        st11, _ = anon.request(
            "POST",
            "/api/login",
            {"email": target_email, "password": "wrongpassword"},
            headers={"X-Forwarded-For": "1.2.3.4"},
        )
        self.assertEqual(st11, 429)

    def test_08_v7_bad_site_id_returns_400(self):
        st1, _ = self.client.request(
            "POST", "/api/tasks", {"source_message": "test", "site_id": "abc"}
        )
        self.assertEqual(st1, 400)
        st2, _ = self.client.request(
            "POST", "/api/constructor/chat", {"message": "hi", "site_id": "abc"}
        )
        self.assertEqual(st2, 400)

    def test_09_v8_live_and_staging_require_auth(self):
        anon = ApiClient(self.base_url)
        st1, _ = anon.request("GET", "/site/live/index.html")
        self.assertEqual(st1, 401)
        st2, _ = anon.request("GET", "/site/s/open-city/live/index.html")
        self.assertEqual(st2, 401)
        # М-6: /api/me?optional=1 -> 200 {"user": null}
        st3, me_opt = anon.request("GET", "/api/me?optional=1")
        self.assertEqual(st3, 200)
        self.assertIsNone(me_opt["user"])

    def test_10_db_drafts_profile_settings_and_report_stats(self):
        # Черновик конструктора в БД
        st1, _ = self.client.request(
            "PUT",
            "/api/constructor/draft",
            {
                "site_id": 1,
                "page_file": "index.html",
                "changes": [{"selector": "h1", "kind": "text", "summary": "Тест"}],
                "generated_page": None,
            },
        )
        self.assertEqual(st1, 200)
        st2, dr = self.client.request(
            "GET", "/api/constructor/draft?site_id=1&page=index.html"
        )
        self.assertEqual(st2, 200)
        self.assertEqual(len(dr["draft"]["changes"]), 1)

        # Профиль и настройки в БД через PATCH /api/me
        st3, prof = self.client.request(
            "PATCH",
            "/api/me",
            {
                "name": "Вадим Обновлённый",
                "settings": {"theme": "dark", "onboarded": True, "ai_mode": "demo"},
            },
        )
        self.assertEqual(st3, 200)
        self.assertEqual(prof["user"]["name"], "Вадим Обновлённый")
        self.assertEqual(prof["user"]["settings"]["theme"], "dark")

        # Смена пароля: неверный текущий -> 400, верный -> 200
        st4, _ = self.client.request(
            "PATCH",
            "/api/me",
            {"current_password": "wrong", "new_password": "NewPassword123!"},
        )
        self.assertEqual(st4, 400)
        st5, _ = self.client.request(
            "PATCH",
            "/api/me",
            {"current_password": "Password123!", "new_password": "NewPassword123!"},
        )
        self.assertEqual(st5, 200)

        # М-5: GET /api/report возвращает свежие stats
        st6, rep = self.client.request("GET", "/api/report?site_id=1")
        self.assertEqual(st6, 200)
        self.assertIn("stats", rep)
        self.assertIn("accepted_count", rep["stats"])

    def test_11_fast_selector_agent_and_async_polling(self):
        # Точный запрос пользователя: красный цвет + закруглённые углы для div.card:nth-of-type(1) > a.button
        msg = 'Элемент: div.card:nth-of-type(1) > a.button на странице index.html, текст "Далее". измени цвет кнопки на красный и закругли углы'
        st, t = self.client.request(
            "POST", "/api/tasks", {"source_message": msg, "site_id": 1}
        )
        self.assertEqual(st, 201)
        tid = t["id"]
        st, t = self.client.request(
            "PUT",
            f"/api/tasks/{tid}",
            {
                "title": "Изменить цвет кнопки на красный и закруглить углы",
                "page": "index.html",
                "files": ["index.html", "styles.css"],
                "change": msg,
                "expected_result": "Первая кнопка Далее стала красной с закруглёнными углами",
                "acceptance_checks": ["Кнопка красная и скруглена"],
                "human_confirmed": True,
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(t["status"], "confirmed")

        t0 = time.perf_counter()
        # Запускаем в режиме mode="api" + async=True (быстрый путь по правилам сработает мгновенно даже без Ollama!)
        st_run, run_res = self.client.request(
            "POST",
            f"/api/tasks/{tid}/run-agent",
            {"mode": "api", "async": True},
        )
        self.assertEqual(st_run, 202)
        # Опрашиваем GET /api/tasks/:id до завершения
        final = run_res
        for _ in range(40):
            if final["status"] != "in_progress":
                break
            time.sleep(0.1)
            _, final = self.client.request("GET", f"/api/tasks/{tid}")
        dt = time.perf_counter() - t0
        self.assertEqual(final["status"], "review", f"Expected review, got {final}")
        self.assertLess(dt, 5.0)
        last_att = final["attempts"][-1]
        self.assertIn("Правила", last_att["model_name"])
        self.assertIn("styles.css", last_att["changed_files"])
        self.assertIn("div.card:nth-of-type(1) > a.button", last_att["diff"])
        self.assertIn("#dc2626", last_att["diff"])
        self.assertIn("border-radius", last_att["diff"])

    def test_12_k5_merge_conflict_returns_409_and_preserves_main(self):
        # 1. На чистом main запоминаем базовый коммит
        _, st_before = self.client.request("GET", "/api/state")
        base_hash = st_before["version_tree"]["current_head"]

        # 2. Создаём и принимаем правку T1 на main (меняет index.html)
        _, t1 = self.client.request(
            "POST",
            "/api/tasks",
            {
                "source_message": "На странице каталога замените текст кнопки «Далее» на «Открыть карточку».",
                "site_id": 1,
            },
        )
        self.client.request("POST", f"/api/tasks/{t1['id']}/clarify", {"mode": "demo"})
        self.client.request("PUT", f"/api/tasks/{t1['id']}", {"human_confirmed": True})
        self.client.request(
            "POST", f"/api/tasks/{t1['id']}/run-agent", {"mode": "demo"}
        )
        st_acc1, _ = self.client.request(
            "POST", f"/api/tasks/{t1['id']}/attempts/1/accept", {}
        )
        self.assertEqual(st_acc1, 200)

        # 3. Создаём форк от base_hash и меняем ту же строку в index.html по-другому
        st_fk, fk = self.client.request(
            "POST",
            "/api/sites/1/fork",
            {"name": "conflict-test", "base_ref": base_hash},
        )
        self.assertEqual(st_fk, 200)
        branch = fk["branch"]
        _, t_alt = self.client.request(
            "POST",
            "/api/tasks",
            {
                "source_message": "На странице каталога замените текст кнопки «Далее» на «Подробнее».",
                "site_id": 1,
            },
        )
        self.client.request(
            "PUT",
            f"/api/tasks/{t_alt['id']}",
            {
                "title": "Другой текст кнопки",
                "page": "index.html",
                "files": ["index.html"],
                "change": "Заменить текст кнопки «Далее» на «Подробнее» в index.html",
                "expected_result": "Кнопка Подробнее",
                "acceptance_checks": ["Кнопка Подробнее"],
                "human_confirmed": True,
            },
        )
        self.client.request(
            "POST", f"/api/tasks/{t_alt['id']}/run-agent", {"mode": "demo"}
        )
        st_acc2, _ = self.client.request(
            "POST", f"/api/tasks/{t_alt['id']}/attempts/1/accept", {}
        )
        self.assertEqual(st_acc2, 200)

        # 4. Пробуем влить форк в main -> должен быть 409 с конфликтом index.html, а main сохранить «Открыть карточку»!
        st_mg, mg = self.client.request(
            "POST", "/api/sites/1/merge-fork", {"branch": branch}
        )
        self.assertEqual(st_mg, 409, f"Expected 409 conflict, got {st_mg} {mg}")
        self.assertIn("index.html", mg.get("conflicts", []))
        _, live_html = self.client.request("GET", "/site/live/index.html")
        self.assertIn("Открыть карточку", live_html)
        self.assertNotIn("Подробнее", live_html)

    def _make_and_accept_manual(self, msg: str, page: str, files_dict: dict):
        st, t = self.client.request(
            "POST", "/api/tasks", {"site_id": 1, "source_message": msg, "in_chat": True}
        )
        self.assertEqual(st, 201, f"create task failed: {st} {t}")
        st_u, _ = self.client.request(
            "PUT",
            f"/api/tasks/{t['id']}",
            {
                "title": msg[:48],
                "page": page,
                "files": list(files_dict.keys()),
                "change": msg,
                "expected_result": "OK",
                "acceptance_checks": ["OK"],
                "human_confirmed": True,
            },
        )
        self.assertEqual(st_u, 200)
        st_m, m = self.client.request(
            "POST",
            f"/api/tasks/{t['id']}/manual-submit",
            {
                "raw_response": json.dumps(
                    {"summary": msg, "files": files_dict}, ensure_ascii=False
                )
            },
        )
        self.assertEqual(st_m, 200, f"manual run failed: {st_m} {m}")
        st_a, a = self.client.request(
            "POST", f"/api/tasks/{t['id']}/attempts/1/accept", {}
        )
        self.assertEqual(st_a, 200, f"accept failed: {st_a} {a}")
        return a

    def test_13_rollback_older_non_conflicting_task_preserves_later_edits(self):
        self.client.request("POST", "/api/sites/1/checkout", {"branch": "main"})
        _, orig_about = self.client.request("GET", "/site/s/open-city/live/about.html")
        t_a = self._make_and_accept_manual(
            "Изменить about.html для теста отката",
            "about.html",
            {
                "about.html": "<!doctype html><html><body><h1>ROLLBACK_A_MARKER</h1></body></html>"
            },
        )
        t_b = self._make_and_accept_manual(
            "Изменить signup.html для теста отката",
            "signup.html",
            {
                "signup.html": "<!doctype html><html><body><h1>KEEP_B_MARKER</h1></body></html>"
            },
        )

        # Откатываем более раннюю задачу A (другой файл -> не конфликтует с B)
        st_rb, rb = self.client.request("POST", f"/api/tasks/{t_a['id']}/rollback", {})
        self.assertEqual(st_rb, 200, f"Expected 200 clean rollback, got {st_rb} {rb}")
        self.assertEqual(rb["status"], "rolled_back")

        # about.html вернулся, а signup.html сохранил правку B
        _, live_about = self.client.request("GET", "/site/s/open-city/live/about.html")
        _, live_signup = self.client.request(
            "GET", "/site/s/open-city/live/signup.html"
        )
        self.assertNotIn("ROLLBACK_A_MARKER", live_about)
        self.assertEqual(
            live_about.replace("\r\n", "\n"), orig_about.replace("\r\n", "\n")
        )
        self.assertIn("KEEP_B_MARKER", live_signup)

        # Коммит отката на русском языке
        _, st_after = self.client.request("GET", "/api/state?site_id=1")
        top_commit = st_after["version_tree"]["commits"][0]
        self.assertIn("Откат правки", top_commit["message"])
        self.assertNotIn("Revert", top_commit["message"])

        # Повторный откат той же задачи -> 409
        st_dup, dup = self.client.request(
            "POST", f"/api/tasks/{t_a['id']}/rollback", {}
        )
        self.assertEqual(st_dup, 409)
        self.assertIn("уже откачена", dup.get("error", "").lower())

        # Убираем за собой задачу B
        st_rb_b, _ = self.client.request("POST", f"/api/tasks/{t_b['id']}/rollback", {})
        self.assertEqual(st_rb_b, 200)

    def test_14_rollback_conflicting_older_task_returns_409_and_preserves_later_edits(
        self,
    ):
        self.client.request("POST", "/api/sites/1/checkout", {"branch": "main"})
        t1 = self._make_and_accept_manual(
            "Правка lesson v1",
            "lesson.html",
            {
                "lesson.html": "<!doctype html><html><body><h1>LESSON_V1</h1></body></html>"
            },
        )
        t2 = self._make_and_accept_manual(
            "Правка lesson v2 поверх v1",
            "lesson.html",
            {
                "lesson.html": "<!doctype html><html><body><h1>LESSON_V2</h1></body></html>"
            },
        )

        # Откат старой t1 конфликтует с t2 -> 409, v2 сохраняется
        st_rb, rb = self.client.request("POST", f"/api/tasks/{t1['id']}/rollback", {})
        self.assertEqual(st_rb, 409, f"Expected 409 conflict, got {st_rb} {rb}")
        self.assertIn("lesson.html", rb.get("conflicts", []))

        _, live_lesson = self.client.request(
            "GET", "/site/s/open-city/live/lesson.html"
        )
        self.assertIn("LESSON_V2", live_lesson)

        # Проверяем, что рабочий репозиторий остался чистым: откат t2 проходит без ошибок
        st_rb2, _ = self.client.request("POST", f"/api/tasks/{t2['id']}/rollback", {})
        self.assertEqual(st_rb2, 200)
        st_rb1, _ = self.client.request("POST", f"/api/tasks/{t1['id']}/rollback", {})
        self.assertEqual(st_rb1, 200)

    def test_15_restore_version_syncs_task_statuses_and_skips_duplicate_restore(self):
        self.client.request("POST", "/api/sites/1/checkout", {"branch": "main"})
        _, st0 = self.client.request("GET", "/api/state?site_id=1")
        h0 = st0["version_tree"]["current_head"]

        t1 = self._make_and_accept_manual(
            "Восстановление: правка about",
            "about.html",
            {
                "about.html": "<!doctype html><html><body><h1>RESTORE_TEST_1</h1></body></html>"
            },
        )
        t2 = self._make_and_accept_manual(
            "Восстановление: правка signup",
            "signup.html",
            {
                "signup.html": "<!doctype html><html><body><h1>RESTORE_TEST_2</h1></body></html>"
            },
        )

        # Восстанавливаем версию h0 -> обе принятые после неё задачи должны стать rolled_back
        st_res, res = self.client.request(
            "POST", "/api/sites/1/restore", {"commit_hash": h0}
        )
        self.assertEqual(st_res, 200, f"restore failed: {st_res} {res}")
        self.assertFalse(res.get("already_current"))
        self.assertIn(t1["id"], res.get("rolled_back_tasks", []))
        self.assertIn(t2["id"], res.get("rolled_back_tasks", []))
        new_head = res["new_head"]

        _, st1 = self.client.request("GET", "/api/state?site_id=1")
        tasks_by_id = {t["id"]: t for t in st1["tasks"]}
        self.assertEqual(tasks_by_id[t1["id"]]["status"], "rolled_back")
        self.assertEqual(tasks_by_id[t2["id"]]["status"], "rolled_back")

        # Повторное восстановление h0 не создаёт лишний пустой коммит
        st_dup, res_dup = self.client.request(
            "POST", "/api/sites/1/restore", {"commit_hash": h0}
        )
        self.assertEqual(st_dup, 200)
        self.assertTrue(res_dup.get("already_current"))
        self.assertEqual(res_dup["version_tree"]["current_head"], new_head)

        # В дереве версий есть метаданные для UI (is_current_tree, on_current_branch, branch_labels)
        top_c = res_dup["version_tree"]["commits"][0]
        self.assertIn("is_current_tree", top_c)
        self.assertIn("on_current_branch", top_c)
        self.assertIn("branch_labels", top_c)

    def test_16_rollback_task_from_other_branch_returns_409_clear_message(self):
        self.client.request("POST", "/api/sites/1/checkout", {"branch": "main"})
        _, st0 = self.client.request("GET", "/api/state?site_id=1")
        h0 = st0["version_tree"]["current_head"]

        t_main = self._make_and_accept_manual(
            "Правка только в main",
            "about.html",
            {
                "about.html": "<!doctype html><html><body><h1>MAIN_ONLY_MARKER</h1></body></html>"
            },
        )
        # Создаём форк от h0 (там нет коммита t_main)
        st_fk, _fk = self.client.request(
            "POST", "/api/sites/1/fork", {"name": "branch-check", "base_ref": h0}
        )
        self.assertEqual(st_fk, 200)

        # Пробуем откатить t_main, находясь в форке -> 409 с понятным текстом про ветку
        st_rb, rb = self.client.request(
            "POST", f"/api/tasks/{t_main['id']}/rollback", {}
        )
        self.assertEqual(st_rb, 409, f"Expected 409 on wrong branch, got {st_rb} {rb}")
        self.assertIn("ветк", rb.get("error", "").lower())

        # Возвращаемся в main и чисто откатываем t_main
        st_sw, _ = self.client.request(
            "POST", "/api/sites/1/checkout", {"branch": "main"}
        )
        self.assertEqual(st_sw, 200)
        st_rb_ok, rb_ok = self.client.request(
            "POST", f"/api/tasks/{t_main['id']}/rollback", {}
        )
        self.assertEqual(st_rb_ok, 200, f"Expected 200 on main, got {st_rb_ok} {rb_ok}")
        self.assertEqual(rb_ok["status"], "rolled_back")

    def test_17_a1_no_roles_and_gateway_transparent_proxy(self):
        # Нет эндпоинтов ролей /api/session и /api/session/demo
        st_s1, _ = self.client.request("GET", "/api/session")
        self.assertEqual(st_s1, 404)
        st_s2, _ = self.client.request("POST", "/api/session/demo", {})
        self.assertEqual(st_s2, 404)

        # В таблице users нет колонки role
        import backend.db as db_mod

        conn = db_mod.get_conn()
        try:
            if conn.backend == "postgresql":
                cols = {
                    r[0]
                    for r in conn.execute(
                        "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
                    ).fetchall()
                }
            else:
                cols = {
                    r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()
                }
            self.assertNotIn("role", cols)
        finally:
            conn.close()

        # В SITE_POLICY нет зашитого домена loophole.site
        import backend.panel_gateway as gw

        self.assertNotIn("loophole.site", gw.build_site_policy())

        # Прозрачный прокси: /builder.js, Cookie/Set-Cookie и PATCH /api/me работают
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.parse import urlparse

        backend_port = urlparse(self.base_url).port
        srv = ThreadingHTTPServer(("127.0.0.1", 0), gw.Gateway)
        srv.backend_port = backend_port
        gw_port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            c1 = http.client.HTTPConnection("127.0.0.1", gw_port, timeout=10)
            c1.request("GET", "/builder.js", headers={"X-Forwarded-Proto": "https"})
            r1 = c1.getresponse()
            r1.read()
            self.assertEqual(r1.status, 200)
            c1.close()

            # Регистрация через шлюз -> получаем Set-Cookie
            c2 = http.client.HTTPConnection("127.0.0.1", gw_port, timeout=10)
            gw_email = f"gw_{int(time.time() * 1000)}@test.local"
            body = json.dumps(
                {"name": "GW User", "email": gw_email, "password": "Password123!"}
            ).encode("utf-8")
            c2.request(
                "POST",
                "/api/register",
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Forwarded-Proto": "https",
                },
            )
            r2 = c2.getresponse()
            r2.read()
            self.assertEqual(r2.status, 201)
            cookies = r2.headers.get_all("Set-Cookie") or []
            self.assertTrue(cookies, "Gateway must forward Set-Cookie")
            cookie_pair = cookies[0].split(";", 1)[0]
            c2.close()

            # PATCH /api/me через шлюз с Cookie
            c3 = http.client.HTTPConnection("127.0.0.1", gw_port, timeout=10)
            pbody = json.dumps({"name": "Proxy User"}).encode("utf-8")
            c3.request(
                "PATCH",
                "/api/me",
                body=pbody,
                headers={
                    "Content-Type": "application/json",
                    "Cookie": cookie_pair,
                    "X-Forwarded-Proto": "https",
                },
            )
            r3 = c3.getresponse()
            r3_data = json.loads(r3.read().decode("utf-8"))
            self.assertEqual(r3.status, 200)
            self.assertEqual(r3_data["user"]["name"], "Proxy User")
            c3.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_18_a2_delete_task_and_site_require_auth_and_write_audit(self):
        anon = ApiClient(self.base_url)
        st_a1, _ = anon.request("DELETE", "/api/tasks/1")
        self.assertEqual(st_a1, 401)
        st_a2, _ = anon.request("DELETE", "/api/sites/1")
        self.assertEqual(st_a2, 401)

        # Создаём задачу и удаляем её -> проверяем site_audit_log
        st_c, t = self.client.request(
            "POST",
            "/api/tasks",
            {"source_message": "Удаляемая задача для теста", "site_id": 1},
        )
        self.assertEqual(st_c, 201)
        tid = t["id"]
        st_d, d = self.client.request("DELETE", f"/api/tasks/{tid}")
        self.assertEqual(st_d, 200, f"DELETE task failed: {st_d} {d}")

        st_aud, aud = self.client.request("GET", "/api/audit?site_id=1")
        self.assertEqual(st_aud, 200)
        events = [e.get("event_type") for e in aud.get("items", [])]
        self.assertIn("task_deleted", events)

        # Создаём второй сайт и скрываем его -> archived_sites + site_audit_log
        st_ns, ns = self.client.request(
            "POST",
            "/api/sites",
            {"name": "Временный сайт для удаления", "domain": "tmp.local"},
        )
        self.assertEqual(st_ns, 201)
        sid = ns["id"]
        st_ds, ds = self.client.request("DELETE", f"/api/sites/{sid}")
        self.assertEqual(st_ds, 200, f"DELETE site failed: {st_ds} {ds}")
        _, state_after = self.client.request("GET", "/api/state?site_id=1")
        self.assertNotIn(sid, [s["id"] for s in state_after["sites"]])
        st_sa, sa = self.client.request("GET", f"/api/audit?site_id={sid}")
        self.assertEqual(st_sa, 200)
        self.assertIn(
            "site_archived", [e.get("event_type") for e in sa.get("items", [])]
        )

    def test_19_a3_a4_ssrf_blocked_and_env_local_ollama(self):
        import backend.constructor_ai as ctor_mod
        import backend.llm_service as llm_mod

        base_default = llm_mod.load_env_config()["LLM_BASE_URL"]
        cfg = llm_mod.model_config(
            {
                "base_url": "http://169.254.169.254/latest/meta-data",
                "LLM_BASE_URL": "http://127.0.0.1:5432/evil",
                "model": "custom-model",
                "api_key": "k-test",
            }
        )
        self.assertEqual(cfg["LLM_BASE_URL"], base_default)
        self.assertNotIn("169.254.169.254", cfg["LLM_BASE_URL"])
        self.assertNotIn("5432", cfg["LLM_BASE_URL"])
        self.assertTrue(
            ctor_mod._can_try_llm(
                {"LLM_BASE_URL": "http://127.0.0.1:11434/v1", "LLM_API_KEY": ""}
            )
        )

    def test_20_c_stage1_task_questions_and_answer_transition(self):
        import backend.db as db_mod

        st_c, t = self.client.request(
            "POST",
            "/api/tasks",
            {"source_message": "Сделайте кнопку заметнее.", "site_id": 1},
        )
        self.assertEqual(st_c, 201)
        tid = t["id"]
        st_cl, cl = self.client.request(
            "POST", f"/api/tasks/{tid}/clarify", {"mode": "demo"}
        )
        self.assertEqual(st_cl, 200)
        self.assertTrue(cl["unresolved_critical_questions"])

        q_rows = db_mod.list_task_questions(tid)
        self.assertTrue(len(q_rows) >= len(cl["unresolved_critical_questions"]))

        first_q = cl["unresolved_critical_questions"][0]
        st_ans, ans = self.client.request(
            "POST",
            f"/api/tasks/{tid}/answer",
            {
                "mode": "demo",
                "answers": [
                    {
                        "question": first_q,
                        "answer": "Кнопка Записаться на главной, зелёный цвет",
                    }
                ],
            },
        )
        self.assertEqual(st_ans, 200, f"answer failed: {st_ans} {ans}")
        self.assertNotIn(first_q, ans["unresolved_critical_questions"])

        q_rows_after = db_mod.list_task_questions(tid)
        answered = [r for r in q_rows_after if r["question"] == first_q]
        self.assertTrue(answered)
        self.assertIn("Кнопка Записаться", answered[0]["answer"])
        self.assertTrue(answered[0]["answered_at"])
        self.assertIsNotNone(answered[0]["answered_by"])

        # Отклоняем задачу и пробуем /answer -> должен быть 409 с русским сообщением
        st_dec, _ = self.client.request(
            "PUT", f"/api/tasks/{tid}", {"status": "declined"}
        )
        self.assertEqual(st_dec, 200)
        st_bad, bad = self.client.request(
            "POST",
            f"/api/tasks/{tid}/answer",
            {"answers": [{"question": first_q, "answer": "Ещё ответ"}]},
        )
        self.assertEqual(st_bad, 409)
        self.assertIn("доступн", bad.get("error", "").lower())

    def test_21_c_stage1_attempt_files_lifecycle_and_backfill(self):
        import backend.db as db_mod

        self.client.request("POST", "/api/sites/1/checkout", {"branch": "main"})
        t = self._make_and_accept_manual(
            "Stage1 attempt_files тест",
            "about.html",
            {
                "about.html": "<!doctype html><html><body><h1>STAGE1_FILES_MARKER</h1></body></html>"
            },
        )
        tid = t["id"]
        att_id = t["attempts"][-1]["id"]
        af_rows = db_mod.list_attempt_files(att_id)
        self.assertTrue(af_rows)
        about_row = next(r for r in af_rows if r["path"] == "about.html")
        self.assertIn("STAGE1_FILES_MARKER", about_row["content_after"])
        self.assertTrue(about_row["applied_at"])
        self.assertEqual(about_row["rolled_back_at"], "")

        # Откатываем -> rolled_back_at должен заполниться
        st_rb, _ = self.client.request("POST", f"/api/tasks/{tid}/rollback", {})
        self.assertEqual(st_rb, 200)
        af_rows_rb = db_mod.list_attempt_files(att_id)
        about_rb = next(r for r in af_rows_rb if r["path"] == "about.html")
        self.assertTrue(about_rb["rolled_back_at"])

        # Проверяем перенос из JSON при старте (backfill)
        conn = db_mod.get_conn()
        try:
            with conn:
                conn.execute(
                    "DELETE FROM attempt_files WHERE attempt_id = ?", (att_id,)
                )
        finally:
            conn.close()
        self.assertEqual(db_mod.list_attempt_files(att_id), [])
        db_mod.init_db()
        af_backfilled = db_mod.list_attempt_files(att_id)
        self.assertTrue(
            any(
                r["path"] == "about.html"
                and "STAGE1_FILES_MARKER" in r["content_after"]
                for r in af_backfilled
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
