
import unittest
from pathlib import Path

from backend import ollama_agent


class DanglingRemovedIdsTest(unittest.TestCase):
    def test_removed_form_fields_still_used_by_script_are_detected(self):
        before = (Path(__file__).resolve().parent.parent / "site_original" / "signup.html").read_text(encoding="utf-8")
        start = before.index('<label for="level">')
        end = before.index('<label><input type="checkbox" id="rules">')
        after = before[:start] + before[end:]
        self.assertEqual(ollama_agent._dangling_removed_ids(before, before), [])
        self.assertEqual(ollama_agent._dangling_removed_ids(before, after), ["comment", "goal", "sourceOther"])
        fixed = after.replace('["code", "sourceOther", "goal", "comment"]', '["code"]')
        self.assertEqual(ollama_agent._dangling_removed_ids(before, fixed), [])


class SignupScriptRepairTest(unittest.TestCase):
    def _broken(self):
        before = (Path(__file__).resolve().parent.parent / "site_original" / "signup.html").read_text(encoding="utf-8")
        start = before.index('<label for="level">')
        end = before.index('<label><input type="checkbox" id="rules">')
        return before, before[:start] + before[end:]

    def test_removed_fields_are_dropped_from_required_list(self):
        before, after = self._broken()
        repaired, dropped = ollama_agent._drop_removed_ids_from_script_lists(before, after)
        self.assertEqual(dropped, ["comment", "goal", "sourceOther"])
        self.assertIn('const required = ["code"];', repaired)
        self.assertEqual(ollama_agent._dangling_removed_ids(before, repaired), [])

    def test_generic_error_lists_missing_fields_only_when_requested(self):
        before, after = self._broken()
        repaired, _ = ollama_agent._drop_removed_ids_from_script_lists(before, after)
        request = "Добавьте валидацию, чтобы сообщение об ошибке указывало, какие поля не заполнены."
        described = ollama_agent._describe_missing_required_fields(before, repaired, request)
        self.assertNotIn('result.textContent = "Ошибка.";', described)
        self.assertIn('"code": "Учебный код"', described)
        self.assertIn("Заполните обязательные поля: ", described)
        self.assertEqual(ollama_agent._describe_missing_required_fields(before, repaired, "Поменяй цвет кнопки"), repaired)
