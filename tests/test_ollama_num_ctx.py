import json
import os
from pathlib import Path
import unittest
from unittest import mock

from backend import constructor_ai, llm_service, ollama_agent


CFG = {"LLM_BASE_URL": "http://127.0.0.1:11434/v1", "LLM_MODEL": "qwen3:4b"}


class _FakeResponse:
    def __init__(self, content):
        self._body = json.dumps({"message": {"content": content}}).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _CaptureOpener:
    def __init__(self, content='{"ok": true}'):
        self.content = content
        self.bodies = []

    def open(self, req, timeout=None):
        self.bodies.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse(self.content)


def _no_env_ctx():
    env = dict(os.environ)
    env.pop("OLLAMA_NUM_CTX", None)
    return mock.patch.dict(os.environ, env, clear=True)


class DefaultNumCtxTest(unittest.TestCase):
    def test_default_is_3072(self):
        with _no_env_ctx(), mock.patch.object(ollama_agent, "_env_file_value", return_value=""):
            self.assertEqual(ollama_agent.default_num_ctx(), 3072)

    def test_override_from_environment(self):
        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": "4096"}):
            self.assertEqual(ollama_agent.default_num_ctx(), 4096)

    def test_override_from_env_file(self):
        with _no_env_ctx(), mock.patch.object(ollama_agent, "_env_file_value", return_value="2048"):
            self.assertEqual(ollama_agent.default_num_ctx(), 2048)

    def test_invalid_values_fall_back_to_3072(self):
        for raw in ("abc", "0", "-1", "3.5"):
            with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": raw}):
                self.assertEqual(ollama_agent.default_num_ctx(), 3072, raw)


class RequestsUseUnifiedNumCtxTest(unittest.TestCase):
    def _capture(self, call):
        opener = _CaptureOpener()
        with _no_env_ctx(), mock.patch.object(ollama_agent, "_env_file_value", return_value=""), \
                mock.patch("urllib.request.build_opener", return_value=opener):
            call()
        self.assertTrue(opener.bodies)
        return [body["options"] for body in opener.bodies]

    def test_agent_chat_default_is_3072(self):
        options = self._capture(lambda: ollama_agent.chat(CFG, {"type": "object"}, "sys", {"x": 1}, predict=64))
        self.assertEqual(options[0]["num_ctx"], 3072)

    def test_agent_chat_respects_override(self):
        opener = _CaptureOpener()
        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": "4096"}), \
                mock.patch("urllib.request.build_opener", return_value=opener):
            ollama_agent.chat(CFG, {"type": "object"}, "sys", {"x": 1}, predict=64)
        self.assertEqual(opener.bodies[0]["options"]["num_ctx"], 4096)

    def test_agent_chat_explicit_context_is_kept(self):
        options = self._capture(
            lambda: ollama_agent.chat(CFG, {"type": "object"}, "sys", {"x": 1}, predict=64, context=4096))
        self.assertEqual(options[0]["num_ctx"], 4096)

    def test_constructor_sends_3072(self):
        options = self._capture(lambda: constructor_ai._call_llm_raw("sys", "usr", CFG))
        self.assertEqual(options[0]["num_ctx"], 3072)

    def test_llm_service_sends_3072(self):
        options = self._capture(lambda: llm_service._call_openai_compat("sys", "usr", "", CFG["LLM_BASE_URL"], "qwen3:4b"))
        self.assertEqual(options[0]["num_ctx"], 3072)


class EditorContextTest(unittest.TestCase):
    def test_retry_and_new_page_keep_configured_context(self):
        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": "3584"}):
            task = {"new_files": [], "files": {"a.html": "short"}}
            self.assertEqual(ollama_agent._edit_budget(task), (3584, 1400))
            self.assertEqual(ollama_agent._edit_budget(task, retry=True), (3584, 1800))
            task["new_files"] = ["b.html"]
            self.assertEqual(ollama_agent._edit_budget(task), (3584, 2000))

    def test_long_file_excerpts_keep_target_in_middle(self):
        target = '<article id="hours">Время работы</article>'
        source = "<head></head>" + "x" * 8000 + target + "y" * 12000 + "</body>"
        excerpts = ollama_agent._file_excerpt(source, 'Добавь атрибут к #hours', 1600)
        self.assertTrue(any(target in excerpt for excerpt in excerpts))
        self.assertLessEqual(sum(map(len, excerpts)), 1600)
        self.assertTrue(all(excerpt in source for excerpt in excerpts))

    def test_invalid_css_is_retried_with_a_specific_error(self):
        task = {
            "files": ["styles.css"], "source_message": "Добавь рамку карточке",
            "attempts": [{"diff": "- color: red;\\n+ color: blue;"}],
        }
        original = ".card { color: red; }"
        edits = [
            {"edits": [{"file": "styles.css", "old": original, "new": ".card {} color: red;", "count": 1}]},
            {"edits": [{"file": "styles.css", "old": original, "new": ".card { color: red; border: 1px solid; }", "count": 1}]},
        ]
        calls = []

        def fake_chat(cfg, schema, prompt, data, **options):
            calls.append((dict(data), options))
            return edits[len(calls) - 1]

        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": "3072"}), mock.patch.object(ollama_agent, "chat", side_effect=fake_chat):
            result = ollama_agent.edit_site(
                CFG, task, {"styles.css": original}, rejection_comment="Сохрани цвет"
            )
        self.assertIn("border:", result["files"]["styles.css"])
        self.assertIn("структура CSS", calls[1][0]["previous_error"])
        self.assertIn("+ color: blue", calls[0][0]["previous_diff"])
        self.assertEqual([options["context"] for _, options in calls], [3072, 3072])


if __name__ == "__main__":
    unittest.main()


class RaisedOutputBudgetTest(unittest.TestCase):
    def test_default_context_gives_comfortable_output_budget(self):
        with mock.patch.dict(os.environ, {"OLLAMA_NUM_CTX": ""}):
            with mock.patch.object(ollama_agent, "_env_file_value", return_value=""):
                task = {"new_files": [], "files": {"signup.html": "<form></form>"}}
                self.assertEqual(ollama_agent._edit_budget(task), (3072, 1400))
                self.assertEqual(ollama_agent._edit_budget(task, retry=True), (3072, 1800))
                task["files"] = {"a.html": "a", "b.html": "b"}
                self.assertEqual(ollama_agent._edit_budget(task), (3072, 1800))
                task["new_files"] = ["c.html"]
                self.assertEqual(ollama_agent._edit_budget(task), (3072, 2000))
                self.assertEqual(ollama_agent.DEFAULT_NUM_CTX, 3072)

    def test_plan_allows_long_clarification_answer(self):
        source = Path(ollama_agent.__file__).read_text(encoding="utf-8")
        self.assertIn("plan_data, predict=1000)", source)
        self.assertNotIn("plan_data, predict=560)", source)
