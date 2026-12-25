import json
import os
import unittest
from pathlib import Path
from unittest import mock

from backend import ollama_agent
from backend.checks import (
    analyze_site_file,
    autofix_js_missing_commas,
    autofix_site_files,
    check_js_syntax,
    js_structure_is_valid,
    js_syntax_problems,
    run_auto_checks,
)

ROOT = Path(__file__).resolve().parent.parent
CFG = {"LLM_BASE_URL": "http://127.0.0.1:11434/v1", "LLM_MODEL": "qwen3:4b"}

CATALOG = (ROOT / "site_original" / "catalog.js").read_text(encoding="utf-8")


def _drop_comma_between_objects(source):
    """Убирает запятую между двумя соседними объектами массива (кейс со скриншота)."""
    marker = "},\n  {"
    assert marker in source, "в catalog.js ожидались объекты массива через запятую"
    return source.replace(marker, "}\n  {", 1)


class ValidJavaScriptTest(unittest.TestCase):
    VALID = [
        "const LESSONS = [\n  { id: 1, title: 'a' },\n  { id: 2, title: 'b' },\n];",
        "const o = { a: 1, b: [1, 2, { c: 3 }], d: { e: { f: 4 } } };",
        "function f(a, b) {\n  if (a) {\n    return b\n  } else {\n    return a\n  }\n}\n{\n  f(1, 2)\n}",
        "const s = '}{, [{]}'; const t = \"\\\" } {\"; const c = `{ } [ ]`;",
        "// comment { [ (\n/* multi\n } ] ) */\nconst x = 1;",
        "const t = `a ${ {x: 1, y: [1, 2]} } b ${cond ? `c ${d}` : ''}`;",
        "const re = /[{}(),]/g; if (a) /x/.test(b); const d = a / b / c;",
        "class A extends B {\n  constructor() { super() }\n  m() { return 1 }\n  get x() { return 2 }\n  static { A.y = 1 }\n}",
        "for (const x of list) { g(x) }\nswitch (v) {\n  case 1: { break }\n  default: break\n}\ntry { a() } catch (e) { b() } finally { c() }",
        "const fns = [() => ({ a: 1 }), x => { return x }, function () {}, async function () {}, function* () {}];",
        "const { a, b: { c }, d = 1, ...rest } = obj; const [p, , q = 2] = arr;",
        "const o = {\n  a() { return 1 },\n  get b() { return 2 },\n  async c() {},\n  *d() {},\n  [k]: 1,\n  ...other,\n  e,\n};",
        "const x = [[1]\n[2], a[0][1]]; const y = { k: { b: 1 }['b'] };",
        "const t = cond ? [a ? 1 : 2, 3] : { x: 1 };",
        "a()\nb()\nconst z = 3\n;[1, 2].forEach(v => v)",
    ]

    def test_valid_js_passes(self):
        for source in self.VALID:
            with self.subTest(source=source):
                self.assertTrue(js_structure_is_valid(source, "x.js"), analyze_site_file("x.js", source))

    def test_inline_script_in_html(self):
        html = (
            "<html><body>\n<script src=\"catalog.js\"></script>\n<script>\n"
            "const id = 1;\nLESSONS.forEach(function (l) { if (l.id === id) { render(l) } });\n"
            "</script>\n<script type=\"application/ld+json\">{\"a\": [1, 2]}</script>\n</body></html>"
        )
        self.assertTrue(js_structure_is_valid(html, "index.html"))

    def test_script_with_src_body_is_ignored(self):
        html = "<html><body><script src=\"a.js\">{ broken</script></body></html>"
        self.assertTrue(js_structure_is_valid(html, "index.html"))


class InvalidJavaScriptTest(unittest.TestCase):
    def test_missing_comma_between_objects_in_array_screenshot_case(self):
        broken = _drop_comma_between_objects(CATALOG)
        problems = analyze_site_file("catalog.js", broken)
        self.assertTrue(problems)
        self.assertEqual(problems[0]["kind"], "comma")
        self.assertIn("массиве", problems[0]["message"])
        self.assertFalse(js_structure_is_valid(broken, "catalog.js"))

    def test_missing_comma_between_object_fields(self):
        broken = "const lesson = {\n  id: 7\n  title: \"Робот\",\n  price: 0,\n};"
        problems = analyze_site_file("catalog.js", broken)
        self.assertTrue(problems)
        self.assertIn("объекте", problems[0]["message"])

    def test_missing_comma_between_methods(self):
        self.assertFalse(js_structure_is_valid("const o = {\n  a() { return 1 }\n  b() { return 2 }\n};"))

    def test_missing_comma_bracket_before_object(self):
        self.assertFalse(js_structure_is_valid("const a = [[1]\n  { b: 2 }];"))

    def test_missing_comma_in_inline_script(self):
        html = "<html><body>\n<script>\nconst a = [\n  { id: 7 }\n  { id: 6 }\n];\n</script>\n</body></html>"
        problems = analyze_site_file("index.html", html)
        self.assertTrue(problems)
        self.assertEqual(problems[0]["line"], 5)

    def test_invalid_json_script(self):
        html = "<html><body><script type=\"application/json\">{\"a\": }</script></body></html>"
        self.assertFalse(js_structure_is_valid(html, "index.html"))

    def test_unbalanced_brackets(self):
        cases = {
            "paren_unclosed": "function f(a, b {\n  return a;\n}",
            "paren_extra": "const a = f(1, 2));",
            "square_unclosed": "const a = [1, 2;\nconst b = 3;",
            "square_extra": "const a = [1, 2]];",
            "brace_unclosed": "function f() {\n  if (a) {\n    b();\n  }\n",
            "brace_extra": "function f() {\n  a();\n}\n}",
            "mismatch": "const a = [1, 2);",
        }
        for name, source in cases.items():
            with self.subTest(case=name):
                problems = analyze_site_file("x.js", source)
                self.assertTrue(any(p["kind"] == "bracket" for p in problems), (name, problems))

    def test_error_text_is_clear(self):
        text = check_js_syntax("catalog.js", _drop_comma_between_objects(CATALOG))
        self.assertIn("catalog.js", text)
        self.assertIn("пропущена запятая", text)
        self.assertNotRegex(text, r"\b(ты|исправь|проверь)\b")


class AutofixTest(unittest.TestCase):
    def test_autofix_missing_comma_between_objects_in_array(self):
        broken = _drop_comma_between_objects(CATALOG)
        fixed, count = autofix_js_missing_commas("catalog.js", broken)
        self.assertEqual(count, 1)
        self.assertEqual(fixed, CATALOG)
        self.assertTrue(js_structure_is_valid(fixed, "catalog.js"))

    def test_autofix_inline_script(self):
        html = "<html><body>\n<script>\nconst a = [\n  { id: 7 }\n  { id: 6 }\n];\n</script>\n</body></html>"
        fixed, count = autofix_js_missing_commas("index.html", html)
        self.assertEqual(count, 1)
        self.assertIn("{ id: 7 },", fixed)
        self.assertTrue(js_structure_is_valid(fixed, "index.html"))

    def test_autofix_does_not_touch_valid_files(self):
        for path in [ROOT / "frontend" / "app.js", ROOT / "site_original" / "catalog.js", ROOT / "site_original" / "index.html"]:
            source = path.read_text(encoding="utf-8")
            fixed, count = autofix_js_missing_commas(path.name, source)
            self.assertEqual((fixed, count), (source, 0), path)

    def test_autofix_leaves_unbalanced_brackets_for_retry(self):
        broken = "const a = [\n  { id: 7 },\n  { id: 6 }\n;\n"
        fixed, count = autofix_js_missing_commas("catalog.js", broken)
        self.assertEqual(count, 0)
        self.assertFalse(js_structure_is_valid(fixed, "catalog.js"))

    def test_autofix_site_files_only_js_and_html(self):
        files = {"styles.css": "a { b: c }", "catalog.js": _drop_comma_between_objects(CATALOG)}
        result, names = autofix_site_files(files)
        self.assertEqual(names, ["catalog.js"])
        self.assertEqual(result["catalog.js"], CATALOG)


class RepositoryFilesTest(unittest.TestCase):
    def test_existing_js_and_html_files_pass(self):
        checked = []
        skip_parts = {".git", "node_modules", "__pycache__"}
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".js", ".mjs", ".html", ".htm"}:
                continue
            if skip_parts & set(path.parts):
                continue
            rel = path.relative_to(ROOT).as_posix()
            problems = analyze_site_file(path.name, path.read_text(encoding="utf-8", errors="replace"))
            self.assertEqual(problems, [], f"{rel}: {problems[:3]}")
            checked.append(rel)
        self.assertIn("frontend/app.js", checked)
        self.assertTrue(any(r.startswith("site_original/") and r.endswith("catalog.js") for r in checked))
        self.assertTrue(any(r.startswith("site_original/") and r.endswith(".html") for r in checked))


class AutoChecksIntegrationTest(unittest.TestCase):
    def _checks(self, base, proposed, changed):
        return run_auto_checks({"acceptance_checks": [], "files": changed}, base, proposed, changed, [])

    def test_broken_js_fails_auto_check(self):
        broken = CATALOG.replace("price: 0,\n    description", "price: 0\n    description", 1)
        self.assertNotEqual(broken, CATALOG)
        checks = self._checks({"catalog.js": CATALOG}, {"catalog.js": broken}, ["catalog.js"])
        js = [c for c in checks if c["id"] == "js_syntax"]
        self.assertEqual(len(js), 1)
        self.assertEqual(js[0]["status"], "fail")

    def test_valid_js_passes_auto_check(self):
        checks = self._checks({"catalog.js": CATALOG}, {"catalog.js": CATALOG + "\n// ok\n"}, ["catalog.js"])
        js = [c for c in checks if c["id"] == "js_syntax"]
        self.assertEqual(js[0]["status"], "pass")

    def test_preexisting_defect_is_not_blamed_on_edit(self):
        broken = CATALOG.replace("price: 0,\n    description", "price: 0\n    description", 1)
        found = js_syntax_problems({"catalog.js": broken + "\n// x\n"}, ["catalog.js"], {"catalog.js": broken})
        self.assertEqual(found, [])


class AgentPipelineTest(unittest.TestCase):
    def _run(self, edits):
        calls = []

        def fake_chat(cfg, schema, prompt, data, **options):
            calls.append(dict(data))
            return edits[min(len(calls) - 1, len(edits) - 1)]

        task = {"files": ["catalog.js"], "source_message": "Добавь занятие в каталог", "attempts": []}
        with mock.patch.object(ollama_agent, "chat", side_effect=fake_chat):
            try:
                result = ollama_agent.edit_site(CFG, task, {"catalog.js": CATALOG})
            except ollama_agent.AgentError as error:
                result = error
        return result, calls

    def _whole(self, new):
        return {"summary": "правка", "edits": [{"file": "catalog.js", "old": CATALOG.strip(), "new": new.strip(), "count": 1}]}

    def test_missing_comma_between_objects_is_autofixed(self):
        proposed = CATALOG.replace("title: \"Основы Python\",", "title: \"Основы Python и JS\",", 1)
        broken = _drop_comma_between_objects(proposed)
        result, calls = self._run([self._whole(broken)])
        self.assertIsInstance(result, dict, result)
        self.assertEqual(len(calls), 1)
        self.assertTrue(js_structure_is_valid(result["files"]["catalog.js"], "catalog.js"))
        self.assertIn("Основы Python и JS", result["files"]["catalog.js"])

    def test_unfixable_js_error_is_retried_with_hint(self):
        bad = CATALOG.replace("price: 0,\n    description", "price: 0\n    description", 1)
        good = CATALOG.replace("title: \"Основы Python\",", "title: \"Основы Python и JS\",", 1)
        result, calls = self._run([self._whole(bad), self._whole(good)])
        self.assertIsInstance(result, dict, result)
        self.assertEqual(len(calls), 2)
        self.assertIn("синтаксис JavaScript", calls[1]["previous_error"])
        self.assertIn("пропущена запятая", calls[1]["previous_error"])
        self.assertEqual(result["files"]["catalog.js"].strip(), good.strip())

    def test_js_still_broken_after_retry_is_rejected(self):
        bad = CATALOG.replace("price: 0,\n    description", "price: 0\n    description", 1)
        result, calls = self._run([self._whole(bad)])
        self.assertIsInstance(result, ollama_agent.AgentError)
        self.assertIn("синтаксис JavaScript", str(result))
        self.assertEqual(len(calls), 2)

    def test_edit_prompt_mentions_commas_and_brackets(self):
        self.assertIn("запятые между элементами массивов", ollama_agent.EDIT_PROMPT)


if __name__ == "__main__":
    unittest.main()
