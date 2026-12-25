import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BuilderBackgroundTests(unittest.TestCase):
    def setUp(self):
        self.src = (ROOT / "frontend" / "builder.js").read_text(encoding="utf-8")

    def test_background_overrides_important_and_image(self):
        self.assertIn("function applyBuilderBackground", self.src)
        self.assertIn("setProperty('background-color', v, 'important')", self.src)
        self.assertIn("setProperty('background-image', 'none', 'important')", self.src)
        self.assertIn("applyBuilderBackground(target, st.backgroundColor || st.background)", self.src)

    def test_background_picker_applies_on_input_and_commits_on_blur(self):
        self.assertIn("input.oninput = applyPreview", self.src)
        self.assertIn("input.onchange = commit", self.src)
        self.assertIn("input.onblur = function ()", self.src)
        self.assertIn("colorPickerBusy", self.src)


if __name__ == "__main__":
    unittest.main()
