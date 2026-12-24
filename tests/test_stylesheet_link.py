import unittest
from unittest.mock import patch

from backend import llm_service, ollama_agent, stylesheet_links


class StylesheetLinkTest(unittest.TestCase):
    def test_screenshot_request_runs_without_ollama(self):
        source = "подключи styles.css к index.html"
        files = {"index.html": "<button>далее</button>" * 6, "styles.css": "button { color: red }"}
        with patch.object(llm_service, "read_workspace_files", return_value=files), patch.object(
            ollama_agent, "chat", side_effect=AssertionError("unexpected Ollama call")
        ):
            card = llm_service.clarify_task({"source_message": source}, mode="api")
            self.assertEqual(card["files"], ["index.html"])
            self.assertEqual(card["unresolved_critical_questions"], [])
            result = llm_service.run_editor_agent({"source_message": source, **card}, files, mode="api")
            old_card = {**card, "change": "В index.html добавить ссылку на styles.css в секцию <head>"}
            old_result = llm_service.run_editor_agent({"source_message": source, **old_card}, files, mode="api")
            self.assertEqual(result, old_result)
        self.assertEqual(set(result["files"]), {"index.html"})
        page = result["files"]["index.html"]
        self.assertIn('<head>\n  <link rel="stylesheet" href="styles.css">\n</head>', page)
        self.assertIn(files["index.html"], page)

    def test_nested_paths_and_duplicates(self):
        page = "<!doctype html>\n<html><head><title>Test</title></head><body></body></html>"
        changed = stylesheet_links.connect_stylesheet(page, "pages/test.htm", "styles/main.css")
        self.assertIn('href="../styles/main.css"', changed)
        with self.assertRaisesRegex(ValueError, "уже подключён"):
            stylesheet_links.connect_stylesheet(changed, "pages/test.htm", "styles/main.css")
        self.assertIsNone(stylesheet_links.requested_link({"source_message": "подключи ../styles.css к index.html"}))
        self.assertIsNone(stylesheet_links.requested_link(
            {"source_message": "подключи styles.css к index.html и поменяй цвет кнопок"}
        ))
