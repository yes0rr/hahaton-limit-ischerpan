"""Тесты на исправления багов из отчёта тестировщика (пустой diff, проверки)."""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.checks import run_auto_checks
from backend.ollama_agent import AgentError
from backend.sandbox import read_workspace_files
from backend.server import _save_attempt_to_db


class EmptyDiffGuardTest(unittest.TestCase):
    def test_auto_checks_fail_when_no_files_changed(self):
        task = {"id": 1, "site_slug": "open-city", "files": ["index.html"]}
        checks = run_auto_checks(
            task=task,
            base_files={"index.html": "<html><body>Hi</body></html>"},
            proposed_files={"index.html": "<html><body>Hi</body></html>"},
            changed_files=[],
            out_of_scope_files=[],
        )
        ids = {c["id"]: c["status"] for c in checks}
        self.assertEqual(ids.get("has_changes"), "fail")

    def test_save_attempt_rejects_empty_diff(self):
        ws = read_workspace_files(site_slug="open-city")
        task = {
            "id": 999991,
            "site_slug": "open-city",
            "files": ["index.html"],
            "attempts": [],
        }
        with self.assertRaises(AgentError) as ctx:
            _save_attempt_to_db(
                task=task,
                mode="demo",
                model_name="qwen3:4b",
                summary="Ничего не поменял",
                proposed_files={"index.html": ws["index.html"]},
                body={},
                model_input=ws,
            )
        self.assertIn("не внёс изменений", str(ctx.exception))


import io
import json
import os
import threading
from unittest import mock

from backend import ollama_agent


class QwenSpeedupTest(unittest.TestCase):
    def test_plan_predict_is_reduced_and_schema_intact(self):
        self.assertLessEqual(ollama_agent.PLAN_NUM_PREDICT, 400)
        self.assertGreaterEqual(ollama_agent.PLAN_NUM_PREDICT, 250)
        self.assertIn("content_status", ollama_agent.PLAN_SCHEMA["properties"])
        self.assertEqual(
            set(ollama_agent.PLAN_SCHEMA["required"]),
            set(ollama_agent.PLAN_SCHEMA["properties"].keys()),
        )

    def test_chat_streams_ndjson_and_sends_keep_alive(self):
        captured = {}

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        lines = [
            json.dumps({"message": {"content": '{"ok":'}, "done": False}).encode(
                "utf-8"
            )
            + b"\n",
            json.dumps({"message": {"content": " true}"}, "done": True}).encode("utf-8")
            + b"\n",
        ]

        class _FakeOpener:
            def open(self, req, timeout=165):
                captured["body"] = json.loads(req.data.decode("utf-8"))
                return _FakeResp(b"".join(lines))

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener()):
            res = ollama_agent.chat(
                {"LLM_BASE_URL": "http://127.0.0.1:11434/v1", "LLM_MODEL": "qwen3:4b"},
                {"type": "object"},
                "sys",
                {"a": 1},
                predict=100,
            )
        self.assertEqual(res, {"ok": True})
        self.assertTrue(captured["body"]["stream"])
        self.assertEqual(captured["body"]["keep_alive"], ollama_agent.OLLAMA_KEEP_ALIVE)

    def test_llm_lock_rejects_concurrent_request(self):
        acquired = ollama_agent._LLM_LOCK.acquire(blocking=False)
        self.assertTrue(acquired)
        try:
            with self.assertRaises(AgentError) as ctx:
                with ollama_agent.acquire_llm_slot(wait_sec=0.05):
                    pass
            self.assertIn("занят", str(ctx.exception))
        finally:
            ollama_agent._LLM_LOCK.release()

    def test_plan_skips_second_content_call_when_content_status_present(self):
        calls = []

        def _fake_chat(cfg, schema, system, data, *, predict, context=4096):
            calls.append((schema, predict))
            return {
                "decision": "clarify",
                "title": "Новый раздел",
                "page": "index.html",
                "files": ["index.html"],
                "change": "Добавить раздел с товарами",
                "expected_result": "Новый раздел",
                "checks": ["Раздел добавлен"],
                "questions": [],
                "reason": "",
                "content_status": "missing",
            }

        with mock.patch.object(ollama_agent, "chat", side_effect=_fake_chat):
            res = ollama_agent.plan(
                {"LLM_BASE_URL": "http://127.0.0.1:11434/v1", "LLM_MODEL": "qwen3:4b"},
                {"source_message": "Добавьте новый раздел со списком товаров"},
                {"index.html": "<html><h1>Главная</h1></html>"},
            )
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], ollama_agent.PLAN_NUM_PREDICT)
        self.assertTrue(any("содержимое" in q.lower() for q in res["questions"]))

    def test_warmup_respects_disable_env(self):
        with mock.patch.dict(os.environ, {"OLLAMA_WARMUP": "0"}):
            with mock.patch("threading.Thread") as th:
                ollama_agent.warmup_model_async()
                th.assert_not_called()


if __name__ == "__main__":
    unittest.main()
