import unittest
from pathlib import Path

from backend import checks
from backend.ollama_agent import requested_price

ROOT = Path(__file__).resolve().parent.parent

SERVICES = """<!doctype html><html><body>
<article class="card service-card"><h3>Полировка кузова</h3>
<p>Мягкая и професиональная полировка.</p>
<span class="price">8 500 ₽</span></article>
<article class="card service-card"><h3>Химчистка</h3><span class="price">18 000 ₽</span></article>
</body></html>"""


def page(year):
    return f"<!doctype html><html><body><main>Страница</main><footer><span>© {year} Студия</span></footer></body></html>"


class TestMob3ReportFixes(unittest.TestCase):
    def test_requested_price_with_thousands_space(self):
        self.assertEqual(requested_price("Поменяй цену «8 500 ₽ → 9 500 ₽»"), 9500.0)
        self.assertEqual(requested_price("Измени цену с 8 500 ₽ на 9 500 ₽"), 9500.0)
        self.assertEqual(requested_price("Поменяй цену на 9 500 ₽"), 9500.0)
        self.assertEqual(requested_price("поменяй цену Эспрессо на -500 ₽"), -500.0)
        self.assertEqual(requested_price("На странице menu.html поменяй цену Эспрессо с 180 ₽ на 210 ₽"), 210.0)

    def test_price_integrity_accepts_spaced_price_without_data_price(self):
        good = SERVICES.replace("8 500 ₽", "9 500 ₽")
        bad = SERVICES.replace("8 500 ₽", "9 900 ₽")
        task = {
            "site_slug": "s4s",
            "source_message": "Поменяй цену «8 500 ₽ → 9 500 ₽»",
            "change": "Поменять цену на 9 500 ₽",
            "files": ["services.html"],
        }
        res_good = {c["id"]: c for c in checks.run_auto_checks(task, {"services.html": SERVICES}, {"services.html": good}, ["services.html"], [])}
        self.assertEqual(res_good["price_integrity:services.html"]["status"], "pass")
        res_bad = {c["id"]: c for c in checks.run_auto_checks(task, {"services.html": SERVICES}, {"services.html": bad}, ["services.html"], [])}
        self.assertEqual(res_bad["price_integrity:services.html"]["status"], "fail")

    def test_all_pages_partial_year_change_warns(self):
        base = {name: page(2021) for name in ("index.html", "services.html", "pricing.html", "contacts.html")}
        partial = dict(base)
        partial["services.html"] = page(2026)
        full = {name: page(2026) for name in base}
        msg = "Замените год 2021 на 2026 на всех 4 страницах"
        task = {"site_slug": "s4s", "source_message": msg, "change": msg, "files": list(base)}
        res = {c["id"]: c for c in checks.run_auto_checks(task, base, partial, ["services.html"], [])}
        self.assertEqual(res["all_pages_coverage"]["status"], "warn")
        self.assertIn("index.html", res["all_pages_coverage"]["detail"])
        res_full = {c["id"]: c for c in checks.run_auto_checks(task, base, full, list(base), [])}
        self.assertNotIn("all_pages_coverage", res_full)

    def test_single_page_request_has_no_all_pages_warning(self):
        base = {"index.html": page(2019), "about.html": page(2019)}
        new = dict(base)
        new["index.html"] = page(2026)
        task = {"site_slug": "open-city", "source_message": "Поменяй год 2019 на 2026 в подвале index.html", "change": "", "files": ["index.html"]}
        res = {c["id"]: c for c in checks.run_auto_checks(task, base, new, ["index.html"], [])}
        self.assertNotIn("all_pages_coverage", res)


if __name__ == "__main__":
    unittest.main()
