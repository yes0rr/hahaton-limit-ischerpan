import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "frontend" / "app.js"


def _extract_function(source, name):
    marker = "function " + name + "("
    start = source.find(marker)
    if start < 0:
        raise AssertionError("missing " + name)
    brace = source.find("{", start)
    depth = 0
    for i in range(brace, len(source)):
        ch = source[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise AssertionError("unclosed " + name)


class ConstructorChatBracketsTest(unittest.TestCase):
    def _render(self, message):
        source = APP.read_text(encoding="utf-8")
        script = "\n".join(
            [
                _extract_function(source, "esc"),
                _extract_function(source, "stripConstructorSelectorPrefix"),
                _extract_function(source, "formatUserMessageHtml"),
                "const CHAT_IMAGE_MARKER_RE = /x/;",
                "function replaceImageMarkersInEscaped(v) { return v; }",
                "process.stdout.write(JSON.stringify(formatUserMessageHtml(process.argv[1])));",
            ]
        )
        proc = subprocess.run(
            ["node", "-e", script, message],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(proc.stdout)

    def test_nested_selector_brackets_are_removed_from_saved_chat_message(self):
        message = "\n".join(
            [
                "Конструктор сайтов: правки на странице index.html.",
                "Список изменений:",
                '1. [body] Добавлен блок: heading (Новый заголовок раздела)',
                '2. [[data-nm-block="heading-1"]] Изменён текст (было: "Новый заголовок раздела" -> стало: "Новый заголовок раз")',
                '3. [[data-nm-block="heading-1"]] Блок перемещён выше',
                '4. [[data-nm-block="heading-1"]] Блок перемещён ниже',
                "5. [main > h2:nth-of-type(1)] Блок перемещён выше",
            ]
        )
        html = self._render(message)
        self.assertIn("Правки из конструктора", html)
        self.assertIn("правки на странице index.html.", html)
        self.assertIn("<li>1. Добавлен блок: heading (Новый заголовок раздела)</li>", html)
        self.assertIn(
            '<li>2. Изменён текст (было: &quot;Новый заголовок раздела&quot; -&gt; стало: &quot;Новый заголовок раз&quot;)</li>',
            html,
        )
        self.assertIn("<li>3. Блок перемещён выше</li>", html)
        self.assertIn("<li>4. Блок перемещён ниже</li>", html)
        self.assertIn("<li>5. Блок перемещён выше</li>", html)
        self.assertNotIn("]", html)
        self.assertNotIn("data-nm-block", html)
        self.assertNotIn("[body]", html)

    def test_quoted_bracket_inside_selector_does_not_leave_closing_bracket(self):
        message = "\n".join(
            [
                "Конструктор сайтов: правки на странице index.html.",
                '2. [[data-nm-block="a]b"]] Изменён текст',
            ]
        )
        html = self._render(message)
        self.assertIn("<li>2. Изменён текст</li>", html)
        self.assertNotIn("]", html)


if __name__ == "__main__":
    unittest.main()
