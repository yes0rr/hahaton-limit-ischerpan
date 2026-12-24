import unittest
from unittest.mock import patch

from backend import ollama_agent


class AgentClarificationTest(unittest.TestCase):
    def test_ambiguous_button_request_asks_without_calling_model(self):
        with patch.object(ollama_agent, "chat", side_effect=AssertionError("unexpected model call")):
            result = ollama_agent.plan(
                {}, {"source_message": "Сделайте кнопку заметнее."}, {"index.html": "<button>Далее</button>"}
            )
        self.assertEqual(result["out_of_scope_warning"], "")
        self.assertEqual(len(result["unresolved_critical_questions"]), 2)

    def test_already_changed_label_produces_actionable_error(self):
        task = {
            "source_message": "Замените текст кнопки «Далее» на «Открыть карточку».",
            "files": ["index.html"],
        }
        with patch.object(ollama_agent, "chat", side_effect=AssertionError("unexpected model call")):
            with self.assertRaisesRegex(ollama_agent.AgentError, "уже есть"):
                ollama_agent.edit_site({}, task, {"index.html": "<button>Открыть карточку</button>"})

    def test_missing_both_labels_does_not_claim_change_already_applied(self):
        task = {"source_message": "Замените «Далее» на «Открыть карточку»", "files": ["index.html"]}
        with patch.object(ollama_agent, "chat", side_effect=ollama_agent.AgentError("model called")):
            with self.assertRaisesRegex(ollama_agent.AgentError, "model called"):
                ollama_agent.edit_site({}, task, {"index.html": "<button>Перейти</button>"})


if __name__ == "__main__":
    unittest.main()
