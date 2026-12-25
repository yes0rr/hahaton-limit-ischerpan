import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")


def block(start_marker, end_marker):
    start = APP.index(start_marker)
    return APP[start:APP.index(end_marker, start)]


class TestCodeView(unittest.TestCase):
    def test_dropdown_has_code_option(self):
        self.assertIn('{ value: "code", label: "Просмотр кода" }', APP)
        self.assertIn('codeView ? "code" : state.previewWidth', APP)

    def test_code_mode_is_not_persisted_as_preview_width(self):
        self.assertIn("previewCodeView: false", APP)
        self.assertNotIn('state.previewWidth = "code"', APP)

    def test_code_file_list_includes_css_and_js(self):
        body = block("function previewCodeFilesFor(tab, task)", "function previewCodeFileFor")
        self.assertIn("state.allowedFiles", body)
        self.assertIn("isCodeFileName(file)", body)
        self.assertIn("(html?|css|js|mjs|json|svg|txt|md|xml)", APP)

    def test_leaving_code_view_restores_html_page(self):
        body = block("function leaveCodeView()", "function codeFileUrls")
        self.assertIn("isHtmlPageFile(state.previewFile)", body)
        self.assertIn("previewLastHtml", body)
        # Конструктор и выбор элемента выходят из режима кода.
        self.assertGreaterEqual(APP.count("leaveCodeView();"), 4)

    def test_before_after_urls_for_code(self):
        body = block("function codeFileUrls(file)", "async function fetchCodeText")
        self.assertIn("staging_url_prefix", body)
        self.assertIn('"before/"', body)
        self.assertIn('"live/"', body)

    def test_highlighting_escapes_html(self):
        body = block("function codeToken(cls, text)", "function highlightJsCode")
        self.assertIn("esc(text)", body)
        self.assertIn('id="btnCopyCode"', APP)
        self.assertIn("cv-ln", APP)

    def test_styles_for_code_view(self):
        for sel in (".code-view", ".cv-row.is-changed", ".preview-iframe.is-code-hidden", '[data-theme="dark"] .code-view'):
            self.assertIn(sel, CSS)
        self.assertEqual(CSS.count("{"), CSS.count("}"))

    def test_allowed_files_include_css_and_js(self):
        from backend.sandbox import ALLOWED_FILES
        self.assertIn("styles.css", ALLOWED_FILES)
        self.assertIn("catalog.js", ALLOWED_FILES)


if __name__ == "__main__":
    unittest.main()
