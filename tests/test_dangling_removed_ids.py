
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
