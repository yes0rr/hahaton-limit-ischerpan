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


if __name__ == "__main__":
    unittest.main()
