import unittest
from pathlib import Path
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

    def test_add_buttons_to_existing_group_with_and_without_ids(self):
        self.files["index.html"] = self.files["index.html"].replace("</body>", '<a href="about.html">О нас</a></body>')
        for request, with_ids in (
            ("добавь 6 кнопок в index.html", False),
            ("добавь ещё 6 кнопок в index.html с id btnXX (вместо XX числа от 7 до 12)", True),
        ):
            with self.subTest(request=request):
                result = self.run_request(request)["index.html"]
                self.assertEqual(result.count("<button "), 12)
                self.assertEqual(result.count(">далее</button>"), 12)
                self.assertLess(result.rindex("</button>"), result.index('<a href="about.html">'))
                for number in range(7, 13):
                    self.assertEqual(f'id="btn{number}"' in result, with_ids)

    def test_add_buttons_stops_when_id_range_overlaps(self):
        task = {"source_message": "добавь 6 кнопок в index.html с id btnXX (вместо XX числа от 5 до 10)"}
        card = llm_service.clarify_task(task, mode="api")
        self.assertIn("btn5", card["questions"][0])

    def test_color_all_buttons_preserves_links_and_existing_inline_styles(self):
        self.files["index.html"] = self.files["index.html"].replace(
            'id="btn1"', 'id="btn1" style="border: 0"'
        ).replace("</body>", '<a href="about.html">О нас</a></body>')
        result = self.run_request("измени цвет всех кнопок на красный")["index.html"]
        self.assertEqual(result.count("background-color: #dc2626;"), 6)
        self.assertIn('style="border: 0; background-color: #dc2626;"', result)
        self.assertIn('<a href="about.html">О нас</a>', result)

    def test_model_timeout_is_not_retried_in_background(self):
        failure = ollama_agent.AgentConnectionError("timeout")
        with patch.object(ollama_agent, "chat", side_effect=failure) as call:
            with self.assertRaises(ollama_agent.AgentConnectionError):
                ollama_agent.edit_site(
                    {}, {"files": ["index.html"], "source_message": "Измени оформление"},
                    self.files, background=True,
                )
        call.assert_called_once()
        self.assertEqual(call.call_args.kwargs["timeout"], 240)

    def test_inserts_paragraph_heading_and_link_with_escaped_labels(self):
        self.files["about.html"] = "<html><body></body></html>"
        for request, markup in (
            ("добавь новый абзац «Расписание & контакты»", "<p>Расписание &amp; контакты</p>"),
            ("добавь заголовок «Контакты»", "<h2>Контакты</h2>"),
            ("добавь ссылку «О нас» на about.html в index.html", '<a href="about.html">О нас</a>'),
        ):
            with self.subTest(request=request):
                result = self.run_request(request)["index.html"]
                self.assertIn(markup + "\n</body>", result)

    def test_text_replacement_changes_visible_heading_only(self):
        self.files["index.html"] = (
            '<html><body><h1>Расписание &amp; контакты</h1>'
            '<a href="info.html">Расписание &amp; контакты</a>'
            '<script>const text = "Расписание & контакты";</script></body></html>'
        )
        result = self.run_request("замени заголовок «Расписание & контакты» на «Адрес <офиса>»")["index.html"]
        self.assertIn("<h1>Адрес &lt;офиса&gt;</h1>", result)
        self.assertIn('<a href="info.html">Расписание &amp; контакты</a>', result)
        self.assertIn('const text = "Расписание & контакты"', result)

    def test_custom_footer_update_changes_all_requested_pages_only(self):
        self.files["index.html"] = '<html><body><p>2024</p><footer>© 2024</footer></body></html>'
        self.files["about.html"] = '<html><body><footer><span>2024</span></footer></body></html>'
        result = self.run_request("поменяй год 2024 на 2027 в подвале на всех страницах")
        self.assertEqual(set(result), {"index.html", "about.html"})
        self.assertIn("<p>2024</p><footer>© 2027</footer>", result["index.html"])
        self.assertIn("<span>2027</span>", result["about.html"])

    def test_button_color_handles_ordinary_language_and_semantic_buttons(self):
        self.files["index.html"] = (
            '<button>Далее</button><a class="button" href="/signup"><span>Записаться</span></a>'
            '<input type="submit" value="Сохранить"><a href="/about">О нас</a>'
        )
        result = self.run_request("поменяй цвета кнопок на синий")["index.html"]
        self.assertEqual(result.count("background-color: #2563eb;"), 3)
        self.assertIn('<a href="/about">О нас</a>', result)
        result = self.run_request("измени цвет текста кнопки «Записаться» на белый")["index.html"]
        self.assertEqual(result.count('style="color: #ffffff;"'), 1)
        self.assertIn('href="/signup"><span>Записаться</span>', result)
        result = self.run_request("поменяй цвет кнопки Записаться на синий")["index.html"]
        self.assertEqual(result.count("background-color: #2563eb;"), 1)
        self.assertIn('href="/signup"><span>Записаться</span>', result)


    def test_all_pages_styles_script_generated_buttons_without_touching_js(self):
        self.files["index.html"] = '<html><head></head><body><script src="catalog.js"></script></body></html>'
        self.files["catalog.js"] = """const card = '<a class="button" href="/signup">Записаться</a>';"""
        self.files["about.html"] = '<button>Назад</button>'
        self.files["empty.html"] = '<p>Здесь нет кнопок</p>'
        result = self.run_request("перекрась все кнопки в красный на всех страницах")
        self.assertEqual(set(result), {"index.html", "about.html"})
        self.assertIn("a.button", result["index.html"])
        self.assertIn("background-color: #dc2626", result["about.html"])

    def test_unqualified_button_color_asks_one_specific_question(self):
        task = {"source_message": "поменяй цвета кнопок"}
        card = llm_service.clarify_task(task, mode="api")
        self.assertEqual(len(card["questions"]), 1)
        self.assertIn("Какой цвет", card["questions"][0])
        task = {"source_message": "покрась кнопку «далее» в синий"}
        card = llm_service.clarify_task(task, mode="api")
        self.assertIn("несколько", card["questions"][0])

    def test_uses_answer_for_missing_color_without_calling_model(self):
        task = {
            "source_message": "поменяй цвет кнопок",
            "audit_log": [{"event_type": "question_answered", "details": {"answer": "синий"}}],
        }
        card = llm_service.clarify_task(task, mode="api")
        self.assertEqual(card["files"], ["index.html"])
        proposed = llm_service.run_editor_agent({**task, **card}, self.files, mode="api")
        self.assertEqual(proposed["files"]["index.html"].count("background-color: #2563eb;"), 6)

    def test_styles_button_by_id_without_changing_a_shared_stylesheet(self):
        self.files["index.html"] = (
            '<link rel="stylesheet" href="styles.css"><a id="signup" class="button" href="/signup">Записаться</a>'
        )
        self.files["about.html"] = '<link rel="stylesheet" href="styles.css"><button id="signup">Вернуться</button>'
        result = self.run_request("в index.html перекрась кнопку с id signup в тёмно зелёный")
        self.assertEqual(set(result), {"index.html"})
        self.assertIn('style="background-color: #166534;"', result["index.html"])
        self.assertIn('href="/signup"', result["index.html"])

    def test_eight_presets_have_deterministic_first_response(self):
        root = Path(__file__).resolve().parents[1] / "site_original"
        files = {path.name: path.read_text(encoding="utf-8") for path in root.iterdir() if path.is_file()}
        executable = {"T1", "T4", "T6", "T8"}
        for preset in llm_service.DEFAULT_PRESET_MESSAGES:
            with self.subTest(preset=preset["id"]):
                task = {"source_message": preset["message"], "site_slug": "open-city"}
                card = llm_service.clarify_task(task, mode="api")
                if preset["id"] in executable:
                    self.assertFalse(card["unresolved_critical_questions"], card)
                    result = llm_service.run_editor_agent({**task, **card}, files, mode="api")
                    self.assertTrue(result["files"])
                    self.assertTrue(result["files"].keys() <= set(card["files"]))
                    self.assertTrue(any(files[name] != data for name, data in result["files"].items()))
                else:
                    self.assertTrue(card["unresolved_critical_questions"] or card["out_of_scope_warning"], card)
