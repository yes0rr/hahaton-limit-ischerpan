import json
import subprocess
import unittest
from pathlib import Path

from backend import constructor_edits
from backend.llm_service import _collapse_constructor_task, run_editor_agent

ROOT = Path(__file__).resolve().parents[1]

PAGE = """<!doctype html>
<html lang="ru">
<head><meta charset="UTF-8"><title>Зерно и Пар</title></head>
<body>
  <main>
    <section class="hero">
      <div class="container hero-grid">
        <div class="hero-content">
          <h1>Кофе с характером</h1>
        </div>
        <aside class="promo-card">
          <p class="promo-tag">Акция недели</p>
          <h2>Утренний сет за 300 ₽</h2>
          <p>Любой капучино 300 мл.</p>
        </aside>
      </div>
    </section>
    <section class="section">
      <h2>Хиты кофейни</h2>
    </section>
  </main>
</body>
</html>
"""

PHOTO_MESSAGE = "\n".join([
    "Конструктор сайтов: правки на странице index.html.",
    "Список изменений:",
    '1. [aside > h2] Изменён текст (было: "Утренний сет за 300 ₽" -> стало: "Утренний сет за 300Р")',
    '2. [aside > h2] Изменён текст (было: "Утренний сет за 300Р" -> стало: "Утренний сет за 30Р")',
    '3. [aside > h2] Изменён текст (было: "Утренний сет за 30Р" -> стало: "Утренний сет за 3Р")',
    '4. [aside > h2] Цвет фона -> #e050a7 (было: "rgb(255, 255, 255)" -> стало: "#e050a7")',
])

NODE_LOADER = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const win = { crypto: require("crypto").webcrypto, addEventListener() {}, removeEventListener() {}, location: { href: "http://localhost/" } };
const doc = { addEventListener() {}, getElementById() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; },
  documentElement: { classList: { add() {}, remove() {}, toggle() {} } } };
const ctx = { window: win, document: doc, console, setTimeout, clearTimeout, Math, Date, JSON, Set, Map, Promise };
ctx.globalThis = ctx;
vm.createContext(ctx);
vm.runInContext(src, ctx);
const input = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(input.map((c) => win.NMBuilder.compactChanges(c))));
"""


def change(selector, kind, summary, before, after):
    return {"selector": selector, "kind": kind, "summary": summary, "before": before, "after": after}


class ConstructorChainBackendTests(unittest.TestCase):
    def test_photo_case_chain_is_collapsed(self):
        collapsed = constructor_edits.collapse_message(PHOTO_MESSAGE)
        self.assertIn('1. [aside > h2] Изменён текст (было: "Утренний сет за 300 ₽" -> стало: "Утренний сет за 3Р")', collapsed)
        self.assertNotIn("300Р", collapsed)
        self.assertNotIn("30Р", collapsed)
        self.assertIn("2. [aside > h2] Цвет фона -> #e050a7", collapsed)

    def test_photo_case_applies_without_model(self):
        task = {
            "source_message": PHOTO_MESSAGE, "change": PHOTO_MESSAGE, "files": ["index.html"],
            "title": "Правки из конструктора", "acceptance_checks": ["Текст и фон изменены."],
        }
        result = run_editor_agent(task, {"index.html": PAGE}, mode="api")
        html = result["files"]["index.html"]
        self.assertIn('<h2 style="background-color: #e050a7;">Утренний сет за 3Р</h2>', html)
        self.assertIn("<h2>Хиты кофейни</h2>", html)
        self.assertEqual(result["model_name"], "Правила (правки конструктора)")

    def test_returned_to_original_text_is_dropped(self):
        msg = "\n".join([
            "Конструктор сайтов: правки на странице index.html.",
            "Список изменений:",
            '1. [aside > h2] Изменён текст (было: "Утренний сет за 300 ₽" -> стало: "Другое")',
            '2. [aside > h2] Изменён текст (было: "Другое" -> стало: "Утренний сет за 300 ₽")',
            '3. [aside > h2] Цвет текста -> #112233 (было: "rgb(0, 0, 0)" -> стало: "#112233")',
        ])
        merged = constructor_edits.coalesce(constructor_edits.parse_changes(msg))
        self.assertEqual([c["kind"] for c in merged], ["color"])
        result = constructor_edits.apply_constructor_changes(msg, {"index.html": PAGE}, ["index.html"])
        self.assertIn('<h2 style="color: #112233;">Утренний сет за 300 ₽</h2>', result["index.html"])

    def test_page_outside_confirmed_files_is_not_touched(self):
        self.assertIsNone(constructor_edits.apply_constructor_changes(PHOTO_MESSAGE, {"index.html": PAGE}, ["styles.css"]))

    def test_structural_changes_go_to_model(self):
        msg = "\n".join([
            "Конструктор сайтов: правки на странице index.html.",
            "Список изменений:",
            '1. [aside > h2] Блок удалён (было: "Утренний сет за 300 ₽")',
        ])
        self.assertIsNone(constructor_edits.apply_constructor_changes(msg, {"index.html": PAGE}, ["index.html"]))

    def test_unsafe_style_value_is_rejected(self):
        msg = "\n".join([
            "Конструктор сайтов: правки на странице index.html.",
            "Список изменений:",
            '1. [aside > h2] Цвет фона -> x (было: "rgb(255, 255, 255)" -> стало: "url(javascript:alert(1))")',
        ])
        self.assertIsNone(constructor_edits.apply_constructor_changes(msg, {"index.html": PAGE}, ["index.html"]))

    def test_text_is_escaped(self):
        msg = "\n".join([
            "Конструктор сайтов: правки на странице index.html.",
            "Список изменений:",
            '1. [aside > h2] Изменён текст (было: "Утренний сет за 300 ₽" -> стало: "<b>Сет</b>")',
        ])
        result = constructor_edits.apply_constructor_changes(msg, {"index.html": PAGE}, ["index.html"])
        self.assertIn("&lt;b&gt;Сет&lt;/b&gt;", result["index.html"])
        self.assertNotIn("<b>Сет</b>", result["index.html"])

    def test_collapse_task_copy_keeps_other_tasks(self):
        task = {"source_message": "Замени Далее", "change": "Замени Далее"}
        self.assertIs(_collapse_constructor_task(task), task)
        collapsed = _collapse_constructor_task({"source_message": PHOTO_MESSAGE, "change": PHOTO_MESSAGE})
        self.assertNotIn("30Р", collapsed["source_message"])
        self.assertNotIn("30Р", collapsed["change"])

    def test_nested_selector_with_brackets(self):
        page = PAGE.replace('<h2>Утренний сет за 300 ₽</h2>', '<h2 data-nm-block="promo">Утренний сет за 300 ₽</h2>')
        msg = "\n".join([
            "Конструктор сайтов: правки на странице index.html.",
            "Список изменений:",
            '1. [[data-nm-block="promo"]] Изменён текст (было: "Утренний сет за 300 ₽" -> стало: "Сет")',
        ])
        result = constructor_edits.apply_constructor_changes(msg, {"index.html": page}, ["index.html"])
        self.assertIn(">Сет</h2>", result["index.html"])


class BuilderPropertyCoalescingTests(unittest.TestCase):
    def compact(self, changes):
        proc = subprocess.run(
            ["node", "-e", NODE_LOADER, str(ROOT / "frontend" / "builder.js")],
            input=json.dumps([changes]), capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)[0]

    def test_photo_case_collapses_to_two_rows(self):
        rows = self.compact([
            change("aside > h2", "text", "Изменён текст", "Утренний сет за 300 ₽", "Утренний сет за 300Р"),
            change("aside > h2", "text", "Изменён текст", "Утренний сет за 300Р", "Утренний сет за 30Р"),
            change("aside > h2", "text", "Изменён текст", "Утренний сет за 30Р", "Утренний сет за 3Р"),
            change("aside > h2", "style", "Цвет фона -> #e050a7", "rgb(255, 255, 255)", "#e050a7"),
        ])
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["before"], rows[0]["after"]), ("Утренний сет за 300 ₽", "Утренний сет за 3Р"))
        self.assertEqual(rows[1]["after"], "#e050a7")

    def test_text_chain_split_by_background_still_collapses(self):
        rows = self.compact([
            change("aside > h2", "text", "Изменён текст", "A", "B"),
            change("aside > h2", "style", "Цвет фона -> #e050a7", "rgb(255, 255, 255)", "#e050a7"),
            change("aside > h2", "text", "Изменён текст", "B", "C"),
        ])
        self.assertEqual([(r["before"], r["after"]) for r in rows], [("A", "C"), ("rgb(255, 255, 255)", "#e050a7")])

    def test_noop_chain_removed_and_other_elements_kept(self):
        rows = self.compact([
            change("aside > h2", "text", "Изменён текст", "A", "B"),
            change("aside > h2", "text", "Изменён текст", "B", "A"),
            change("h1", "text", "Изменён текст", "X", "Y"),
            change("aside > h2", "style", "Цвет текста -> #000000", "#111111", "#000000"),
            change("aside > h2", "style", "Цвет фона -> #ffffff", "#eeeeee", "#ffffff"),
        ])
        self.assertEqual([r["selector"] + ":" + r["summary"] for r in rows],
                         ["h1:Изменён текст", "aside > h2:Цвет текста -> #000000", "aside > h2:Цвет фона -> #ffffff"])

    def test_delete_breaks_chain(self):
        rows = self.compact([
            change("aside > h2", "text", "Изменён текст", "A", "B"),
            change("aside > h2", "delete", "Блок удалён", "B", ""),
            change("aside > h2", "text", "Изменён текст", "C", "D"),
        ])
        self.assertEqual(len(rows), 3)

    def test_undo_still_uses_raw_history(self):
        src = (ROOT / "frontend" / "builder.js").read_text(encoding="utf-8")
        self.assertIn("if (bState.changes.length) bState.changes.pop();", src)
        self.assertIn("changes: bState.changes,", src)


if __name__ == "__main__":
    unittest.main()
