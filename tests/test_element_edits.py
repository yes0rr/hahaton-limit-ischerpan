import unittest
from unittest.mock import patch

from backend import llm_service, ollama_agent


REQUEST = "подключи styles.css к index.html. Измение цвета кнопок с id btn1, btn3, btn5 на синий"


class ElementEditsTest(unittest.TestCase):
    def setUp(self):
        self.files = {
            "index.html": "<html><head></head><body>" + "".join(
                f'<button id="btn{i}" class="old">далее</button>' for i in range(1, 7)
            ) + "</body></html>",
            "styles.css": "",
        }
        source = patch.object(llm_service, "read_workspace_files", return_value=self.files)
        source.start()
        self.addCleanup(source.stop)
        model = patch.object(ollama_agent, "chat", side_effect=AssertionError("unexpected Ollama call"))
        model.start()
        self.addCleanup(model.stop)

    def run_request(self, message):
        task = {"source_message": message}
        card = llm_service.clarify_task(task, mode="api")
        self.assertFalse(card["unresolved_critical_questions"], card)
        return llm_service.run_editor_agent({**task, **card}, self.files, mode="api")["files"]

    def test_links_empty_css_and_styles_only_named_buttons(self):
        result = self.run_request(REQUEST)
        self.assertIn('href="styles.css"', result["index.html"])
        self.assertEqual(result["index.html"].count("<button "), 6)
        self.assertIn("button#btn1, button#btn3, button#btn5 {", result["styles.css"])
        self.assertIn("background-color: #2563eb", result["styles.css"])
        self.assertNotIn("#btn2", result["styles.css"])

    def test_unknown_id_asks_instead_of_guessing_by_number(self):
        self.files["index.html"] = "<button>далее</button>" * 6
        card = llm_service.clarify_task({"source_message": REQUEST}, mode="api")
        self.assertIn("btn1", card["questions"][0])
        self.assertEqual(card["files"], [])

    def test_assigns_class_to_selected_button_without_replacing_existing_class(self):
        result = self.run_request('добавь class featured\nЭлемент: #btn3 на странице index.html, текст: "далее"\nHTML: <button>')
        self.assertEqual(result["index.html"].count('class="old featured"'), 1)
        self.assertIn('id="btn3" class="old featured"', result["index.html"])

    def test_assigns_id_to_button_by_number_and_rejects_duplicate(self):
        self.files["index.html"] = '<button id="used">далее</button><button>далее</button>'
        result = self.run_request("добавь id btn2 кнопке №2")
        self.assertIn('<button id="btn2">далее</button>', result["index.html"])
        card = llm_service.clarify_task({"source_message": "добавь id used кнопке №2"}, mode="api")
        self.assertIn("уже используется", card["questions"][0])

    def test_model_can_fill_empty_stylesheet(self):
        result = ollama_agent.apply_edits(
            [{"file": "styles.css", "old": "", "new": "#btn1 { color: blue; }", "count": 1}],
            self.files, ["styles.css"],
        )
        self.assertEqual(result["styles.css"], "#btn1 { color: blue; }")
