import json
import os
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


class EditBudgetUnchangedTest(unittest.TestCase):
    def test_small_compact_edit_uses_3072(self):
        self.assertEqual(
            ollama_agent._edit_budget("editing", {"new_files": [], "files": {"a.html": "short"}}, True), (3072, 960))

    def test_large_compact_edit_still_gets_4096(self):
        large = {"new_files": [], "files": {"a.html": "x" * 9300}}
        self.assertEqual(ollama_agent._edit_budget("editing", large, True), (4096, 1600))

    def test_second_attempt_or_new_files_keep_larger_budget(self):
        self.assertEqual(
            ollama_agent._edit_budget("editing", {"new_files": [], "files": {"a.html": "short"}}, False), (4096, 1600))
        self.assertEqual(
            ollama_agent._edit_budget("editing", {"new_files": ["new.html"], "files": {}}, False), (4096, 2000))


if __name__ == "__main__":
    unittest.main()
