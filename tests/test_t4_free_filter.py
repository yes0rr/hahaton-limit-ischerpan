import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import llm_service, ollama_agent

ROOT = Path(__file__).resolve().parents[1]
T4_MESSAGE = (
    "В каталоге добавьте фильтр «Бесплатно». После выбора должны оставаться только "
    "карточки с нулевой ценой, при снятии фильтра — снова все."
)

# Результат Qwen, который приняли на живом сайте: чекбокс под каталогом и вызов
# несуществующей функции updateCatalog().
BROKEN_QWEN_INDEX = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <title>Каталог занятий</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <main>
    <h1>Каталог занятий</h1>
    <div class="catalog" id="catalog"></div>
  <div class="filter-container">
    <label>
      <input type="checkbox" id="free-filter">
      <span>Бесплатно</span>
    </label>
  </div>
  </main>
  <script src="catalog.js"></script>
  <script>
    const container = document.getElementById("catalog");
    const freeFilter = document.getElementById('free-filter');
    LESSONS.forEach(function (lesson) {
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML =
        "<h2>" + lesson.title + "</h2>" +
        "<div class='price'>" + formatPrice(lesson.price) + "</div>" +
        "<a class='button' href='lesson.html?id=" + lesson.id + "'>Открыть карточку</a>";
      container.appendChild(card);
    });
    freeFilter.addEventListener('change', function() {
      const filter = this.checked ? 0 : null;
      updateCatalog(filter);
    });
  </script>
</body>
</html>
"""


def _original(name):
    return (ROOT / "site_original" / name).read_text(encoding="utf-8")


class T4FreeFilterTest(unittest.TestCase):
    def _run(self, index_html, task_extra=None, mode="api"):
        task = {
            "source_message_id": "C129",
            "source_message": T4_MESSAGE,
            "change": "В index.html добавить фильтр «Бесплатно»",
            "files": ["index.html", "catalog.js"],
            "site_slug": "open-city",
        }
        task.update(task_extra or {})
        files = {"index.html": index_html, "catalog.js": _original("catalog.js")}
        with patch.object(ollama_agent, "edit_site", side_effect=AssertionError("Qwen must not be called for T4")), \
                patch.object(ollama_agent, "endpoint", return_value="http://x"):
            return llm_service.run_editor_agent(task, files, mode=mode), files

    def _check_in_browser(self, html, catalog_js, expect_label=None):
        from playwright.sync_api import sync_playwright

        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "index.html").write_text(html, encoding="utf-8")
            (tmp / "catalog.js").write_text(catalog_js, encoding="utf-8")
            if (ROOT / "site_original" / "styles.css").exists():
                shutil.copy(ROOT / "site_original" / "styles.css", tmp / "styles.css")
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None))
                page = browser.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto((tmp / "index.html").as_uri())
                free = page.locator("#catalogFilters").get_by_role("button", name="Бесплатно")
                # Кнопка внутри панели фильтров, и панель стоит НАД каталогом.
                self.assertEqual(free.count(), 1)
                positions = page.evaluate(
                    """() => {
                        const f = document.getElementById('catalogFilters').getBoundingClientRect();
                        const c = document.getElementById('catalog').getBoundingClientRect();
                        const main = document.querySelector('main').getBoundingClientRect();
                        return {filterBottom: f.bottom, catalogTop: c.top, mainBottom: main.bottom};
                    }"""
                )
                self.assertLessEqual(positions["filterBottom"], positions["catalogTop"] + 1)
                self.assertEqual(page.locator(".filter-container, #free-filter, #freeOnly").count(), 0)
                self.assertEqual(page.locator("#catalog .card").count(), 6)
                free.click()
                self.assertEqual(errors, [])
                self.assertEqual(page.locator("#catalog .card").count(), 4)
                prices = page.locator("#catalog .card .price").all_inner_texts()
                self.assertTrue(all("Бесплатно" in t for t in prices), prices)
                page.locator("#catalogFilters").get_by_role("button", name="Все").click()
                self.assertEqual(page.locator("#catalog .card").count(), 6)
                if expect_label:
                    self.assertEqual(page.locator("#catalog .card a.button").first.inner_text(), expect_label)
                browser.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_t4_on_original_catalog_api_mode(self):
        res, files = self._run(_original("index.html"))
        html = res["files"]["index.html"]
        self.assertLess(html.index('id="catalogFilters"'), html.index('id="catalog"'))
        self._check_in_browser(html, files["catalog.js"], expect_label="Далее")

    def test_t4_repairs_broken_qwen_filter_below_catalog(self):
        res, files = self._run(BROKEN_QWEN_INDEX, {"source_message_id": "T4"}, mode="demo")
        html = res["files"]["index.html"]
        self.assertNotIn("updateCatalog", html)
        self.assertLess(html.index('id="catalogFilters"'), html.index('id="catalog"'))
        self._check_in_browser(html, files["catalog.js"], expect_label="Открыть карточку")

    def test_other_sites_are_not_touched_by_rule(self):
        self.assertIsNone(
            llm_service._apply_free_catalog_filter(
                {"source_message_id": "T4", "site_slug": "other"},
                {"index.html": _original("index.html"), "catalog.js": _original("catalog.js")},
            )
        )


if __name__ == "__main__":
    unittest.main()
