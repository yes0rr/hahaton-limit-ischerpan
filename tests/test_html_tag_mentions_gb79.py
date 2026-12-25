import unittest
from pathlib import Path

from backend import html_tag_mentions
from backend.llm_service import run_editor_agent
from backend import ollama_agent

ROOT = Path(__file__).resolve().parents[1]

PAGE = """<!doctype html>
<html lang="ru">
<head><meta charset="UTF-8"><title>Зерно и Пар</title></head>
<body>
  <header class="site-header">
    <div class="hero-content">
      <h1 style="background-color: #ab1b63;">Кофе с характером</h1>
      <h2>Хиты кофейни</h2>
    </div>
  </header>
  <main><p>Текст абзаца</p><a href="menu.html">Меню</a></main>
  <footer>© 2019 Центр. Учебный пример.</footer>
</body>
</html>
"""


class MentionedTagsTest(unittest.TestCase):
    def test_bare_and_bracketed_tags_are_equal(self):
        for bare, bracketed in (
            ("Поменяй цвет текста тегу h1 на зелёный", "Поменяй цвет текста тегу <h1> на зелёный"),
            ("Поменяй цвет h2 на синий", "Поменяй цвет <h2> на синий"),
            ("Сделай фон header синим", "Сделай фон <header> синим"),
            ("Замени текст footer на «© 2026»", "Замени текст <footer> на «© 2026»"),
        ):
            self.assertEqual(html_tag_mentions.mentioned_tags(bare), html_tag_mentions.mentioned_tags(bracketed))
            self.assertTrue(html_tag_mentions.mentioned_tags(bare))

    def test_closing_and_attributed_brackets(self):
        self.assertEqual(html_tag_mentions.mentioned_tags("внутри </nav>"), ["nav"])
        self.assertEqual(html_tag_mentions.mentioned_tags('тег <section class="hero">'), ["section"])

    def test_single_letter_tags_need_context(self):
        self.assertEqual(html_tag_mentions.mentioned_tags("измени текст тега p на «Привет»"), ["p"])
        self.assertEqual(html_tag_mentions.mentioned_tags("добавь класс элементу a"), ["a"])
        self.assertEqual(html_tag_mentions.mentioned_tags("а потом p и раздел a"), [])
        self.assertEqual(html_tag_mentions.mentioned_tags("Сделайте кнопку заметнее."), [])

    def test_no_false_positive_on_words_and_files(self):
        self.assertEqual(html_tag_mentions.mentioned_tags("открой index.html и styles.css"), [])
        self.assertEqual(html_tag_mentions.mentioned_tags("класс header-inner и h1x"), [])
        self.assertEqual(html_tag_mentions.mentioned_tags("На странице каталога замените текст кнопки «Далее»"), [])
        self.assertEqual(
            html_tag_mentions.mentioned_tags("Внизу на всех страницах стоит 2019 год, поменяйте на 2026."),
            [],
        )

    def test_hint_contains_exact_opening_tag(self):
        hint = html_tag_mentions.tag_hint("цвет текста h1", {"index.html": PAGE, "styles.css": "h1 {}"})
        self.assertEqual(hint[0]["tag"], "h1")
        self.assertEqual(hint[0]["found"][0]["open"], '<h1 style="background-color: #ab1b63;">')
        self.assertEqual(hint[0]["found"][0]["file"], "index.html")
        self.assertEqual(html_tag_mentions.tag_hint("просто текст", {"index.html": PAGE}), [])


class SimpleTagEditTest(unittest.TestCase):
    def _run(self, message, files=None, declared=None):
        files = files or {"index.html": PAGE, "styles.css": "h1 { color: black; }\n"}
        task = {
            "id": 1,
            "source_message": message,
            "change": message,
            "files": declared if declared is not None else ["index.html"],
            "site_slug": "custom-site",
        }
        return run_editor_agent(task, files, mode="api")

    def test_bare_h1_text_color_matches_bracketed(self):
        bare = self._run("Поменяй цвет текста тегу h1 на зелёный на странице index.html")
        bracketed = self._run("Поменяй цвет текста тегу <h1> на зелёный на странице index.html")
        self.assertEqual(bare["files"], bracketed["files"])
        self.assertIn('<h1 style="background-color: #ab1b63; color: #16a34a;">Кофе с характером</h1>', bare["files"]["index.html"])
        self.assertEqual(bare["model_name"], "Правила (правка названного HTML-тега)")

    def test_h2_header_footer(self):
        h2 = self._run("Поменяй цвет текста h2 на красный")
        self.assertIn('<h2 style="color: #dc2626">Хиты кофейни</h2>', h2["files"]["index.html"])
        header = self._run("Поменяй цвет фона header на синий")
        self.assertIn('<header class="site-header" style="background-color: #2563eb">', header["files"]["index.html"])
        footer = self._run("Замени текст footer на «© 2026»")
        self.assertIn("<footer>© 2026</footer>", footer["files"]["index.html"])

    def test_text_and_color_together(self):
        result = self._run("Замени текст h1 на «Кофе» и сделай цвет текста h1 зелёным")
        self.assertIn('color: #16a34a;">Кофе</h1>', result["files"]["index.html"])

    def test_ambiguous_or_complex_requests_are_left_to_model(self):
        files = {"index.html": PAGE.replace("<h2>Хиты кофейни</h2>", "<h2>Хиты</h2><h2>Ещё</h2>")}
        task = {"source_message": "Поменяй цвет текста h2 на красный", "change": "", "files": ["index.html"]}
        self.assertIsNone(html_tag_mentions.simple_tag_edit(task, files))
        task = {"source_message": "Поменяй цвет текста h1 на красный и добавь кнопку", "change": "", "files": ["index.html"]}
        self.assertIsNone(html_tag_mentions.simple_tag_edit(task, {"index.html": PAGE}))
        task = {
            "source_message": "Внизу на всех страницах стоит 2019 год, поменяйте на 2026.",
            "change": "Заменить в теге <footer> год «© 2019» на «© 2026» на всех 4 HTML-страницах сайта.",
            "files": ["index.html"],
        }
        self.assertIsNone(html_tag_mentions.simple_tag_edit(task, {"index.html": PAGE}))

    def test_new_text_with_markup_is_rejected(self):
        task = {"source_message": "Замени текст h1 на «<script>alert(1)</script>»", "change": "", "files": ["index.html"]}
        self.assertIsNone(html_tag_mentions.simple_tag_edit(task, {"index.html": PAGE}))

    def test_edit_prompt_gets_compact_hint(self):
        captured = {}

        def fake_chat(cfg, schema, system, data, **kwargs):
            captured["system"] = system
            captured["data"] = data
            return {"summary": "ok", "edits": [{"file": "index.html", "old": "Хиты кофейни", "new": "Хиты недели", "count": 1}]}

        original = ollama_agent.chat
        ollama_agent.chat = fake_chat
        try:
            task = {
                "source_message": "Сделай заголовок h2 крупнее и заметнее",
                "change": "Сделай заголовок h2 крупнее",
                "files": ["index.html"],
                "acceptance_checks": [],
            }
            ollama_agent._edit_site_impl({"LLM_MODEL": "qwen3:4b"}, task, {"index.html": PAGE})
        finally:
            ollama_agent.chat = original
        self.assertIn("html_tags", captured["data"])
        self.assertEqual(captured["data"]["html_tags"][0]["tag"], "h2")
        self.assertIn("<h2>", captured["data"]["html_tags"][0]["found"][0]["open"])
        self.assertIn("html_tags", captured["system"])


if __name__ == "__main__":
    unittest.main()
