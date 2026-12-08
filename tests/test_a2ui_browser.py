"""Renders A2UI in a real browser. Skipped automatically when Playwright is not installed.
(Optional: pip install playwright && playwright install chromium)"""
import json
import re
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EXAMPLES = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", (ROOT / "skills" / "a2ui-interface" / "SKILL.md").read_text(encoding="utf-8"), re.S)]

JS_APPLY = """(msgs) => {
  A2UI.resetAll(); window.__acts = []; window.__errs = [];
  A2UI.hooks.onClientError = e => window.__errs.push(e);
  document.querySelectorAll('.t-surface').forEach(e => e.remove());
  A2UI.applyMessages(msgs, {
    makeContainer: id => { const c = document.createElement('div'); c.className = 't-surface'; c.dataset.surface = id; document.body.appendChild(c); return c; },
    onAction: a => window.__acts.push(a) });
}"""


class TestRendererInBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            cls.pw = sync_playwright().start()
            cls.browser = cls.pw.chromium.launch()
        except Exception as e:  # not installed / no browser
            raise unittest.SkipTest(f"Playwright browser not available: {e}")
        from werkzeug.serving import make_server
        import app
        cls.srv = make_server("127.0.0.1", 0, app.app, threaded=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "srv"):
            cls.srv.shutdown()
            cls.browser.close()
            cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("dialog", lambda d: self.errors.append("dialog: " + d.message))
        self.page.goto(self.url)
        self.page.wait_for_function("window.A2UI !== undefined")

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def q(self, sel):
        return self.page.eval_on_selector_all(sel, "e => e.length")

    def apply(self, msgs):
        self.page.evaluate(JS_APPLY, msgs)

    # ---------------------------------------------------------------- the five documented examples
    def test_example_table_sorts_and_exports(self):
        self.apply(EXAMPLES[0])
        self.assertEqual(self.q(".a2-table tbody tr"), 3)
        self.assertIn("18,00,000", self.page.inner_text(".a2-table"))
        self.assertEqual(self.page.inner_text(".a2-h3"), "Top paid employees")
        first = lambda: self.page.inner_text(".a2-table tbody tr:first-child td:first-child")  # noqa: E731
        self.assertEqual(first(), "Aarav Sharma")
        self.page.click(".a2-table th >> text=Name")
        self.assertEqual(first(), "Aarav Sharma")  # ascending
        self.page.click(".a2-table th >> text=Name")
        self.assertEqual(first(), "Priya Reddy")   # descending
        self.page.click(".a2-table th >> text=Salary")
        self.assertEqual(self.page.get_attribute(".a2-table th >> text=Salary", "aria-sort"), "ascending")
        self.assertEqual(first(), "Priya Reddy")   # 1,600,000 is the smallest
        self.assertEqual(self.q(".a2-tool"), 1)

    def test_example_stats_chart_and_buttons(self):
        self.apply(EXAMPLES[1])
        self.assertEqual((self.q(".a2-stat"), self.q(".a2-bar"), self.q(".a2-btn")), (2, 3, 2))
        self.assertEqual(self.page.evaluate("getComputedStyle(document.querySelector('.t-surface')).getPropertyValue('--a2-primary')").strip(), "#4F46E5")

    def test_two_way_binding_and_user_action(self):
        self.apply(EXAMPLES[1])
        self.page.fill(".a2-input", "mouse")
        self.page.click(".a2-btn.primary")
        act = self.page.evaluate("window.__acts[0]")
        self.assertEqual((act["name"], act["context"], act["sourceComponentId"], act["label"]), ("search_product", {"query": "mouse"}, "go", "Search"))
        self.assertRegex(act["timestamp"], r"^\d{4}-\d\d-\d\dT")
        self.page.click(".a2-btn >> text=Show pending orders")
        self.assertEqual(self.page.evaluate("window.__acts[1].context"), {})

    def test_template_list(self):
        self.apply(EXAMPLES[2])
        self.assertEqual(self.q(".a2-card"), 2)
        self.assertIn("Order 11", self.page.inner_text(".a2-list"))

    def test_example_form_every_input(self):
        self.apply(EXAMPLES[3])
        self.assertEqual(self.page.inner_text(".a2-sliderval"), "50")
        self.assertEqual(self.page.eval_on_selector(".a2-choice input[value=Sales]", "e => e.checked"), True)  # literalArray start value
        self.page.check(".a2-choice input[value=Finance]")
        self.assertTrue(self.page.eval_on_selector(".a2-choice input[value=HR]", "e => e.disabled"))          # maxAllowedSelections = 2
        self.page.fill(".a2-field input[type=datetime-local]", "2026-12-24T10:30")
        self.page.eval_on_selector(".a2-slider input", "e => { e.value = 80; e.dispatchEvent(new Event('input', {bubbles: true})); }")
        self.assertEqual(self.page.inner_text(".a2-sliderval"), "80")
        self.page.uncheck("label:has-text('Send reminders') input")
        self.page.click(".a2-btn.primary")
        act = self.page.evaluate("window.__acts[0]")
        self.assertEqual(act["context"], {"budget": 80, "when": "2026-12-24T10:30", "remind": False})
        self.assertEqual(self.page.eval_on_selector(".a2-text strong", "e => e.textContent"), "review meeting")  # **bold** mini-markdown
        # modal
        self.assertFalse(self.page.eval_on_selector("dialog.a2-modal", "e => e.open"))
        self.page.click(".a2-modal-trigger")
        self.assertTrue(self.page.eval_on_selector("dialog.a2-modal", "e => e.open"))
        self.assertIn("Plan it", self.page.inner_text("dialog.a2-modal"))
        self.page.click(".a2-modal-close")
        self.assertFalse(self.page.eval_on_selector("dialog.a2-modal", "e => e.open"))

    def test_example_charts_all_kinds(self):
        self.apply(EXAMPLES[4])
        self.assertEqual(self.q(".a2-svg .a2-colbar"), 3)  # column chart
        self.page.click(".a2-tab >> text=Lines")
        svg = self.page.eval_on_selector(".a2-svg", "e => ({paths: e.querySelectorAll('path').length, dots: e.querySelectorAll('circle.a2-dot').length, legend: e.textContent.includes('Units')})")
        self.assertEqual((svg["paths"], svg["dots"], svg["legend"]), (4, 6, True))  # 2 lines + 2 area fills, 3 points x 2 series
        self.page.click(".a2-tab >> text=Share")
        self.assertEqual(self.q(".a2-svg .a2-slice"), 3)
        self.assertIn("Total", self.page.eval_on_selector(".a2-svg", "e => e.textContent"))  # donut centre
        self.assertEqual(self.q(".a2-tool"), 3)  # CSV, SVG, PNG

    # ---------------------------------------------------------------- behaviour
    def test_data_update_changes_bound_text_in_place(self):
        msgs = [{"surfaceUpdate": {"surfaceId": "d", "components": [{"id": "r", "component": {"Text": {"text": {"path": "/name"}}}}]}},
                {"dataModelUpdate": {"surfaceId": "d", "contents": [{"key": "name", "valueString": "before"}]}},
                {"beginRendering": {"surfaceId": "d", "root": "r"}}]
        self.apply(msgs)
        self.assertEqual(self.page.inner_text(".a2-text"), "before")
        self.page.evaluate("() => A2UI.applyMessages([{dataModelUpdate: {surfaceId: 'd', contents: [{key: 'name', valueString: 'after'}]}}], {})")
        self.assertEqual(self.page.inner_text(".a2-text"), "after")

    def test_delete_surface(self):
        self.apply(EXAMPLES[0])
        self.page.evaluate("() => A2UI.applyMessages([{deleteSurface: {surfaceId: 'results'}}], {})")
        self.assertEqual(self.q(".t-surface"), 0)

    def test_hostile_text_stays_text(self):
        evil = "<img src=x onerror=alert(1)><script>alert(2)</script>"
        self.apply([{"surfaceUpdate": {"surfaceId": "x", "components": [{"id": "r", "component": {"Text": {"text": {"literalString": evil}}}}]}},
                    {"beginRendering": {"surfaceId": "x", "root": "r"}}])
        self.assertEqual(self.q(".t-surface img, .t-surface script"), 0)
        self.assertEqual(self.page.inner_text(".a2-text"), evil)

    def test_unknown_component_is_not_rendered_and_is_reported(self):  # the client owns the catalog
        self.apply([{"surfaceUpdate": {"surfaceId": "x", "components": [{"id": "r", "component": {"Script": {"code": "alert(1)"}}}]}},
                    {"beginRendering": {"surfaceId": "x", "root": "r"}}])
        self.assertIn("unsupported component Script", self.page.inner_text(".a2-missing"))
        self.assertIn("not supported", self.page.evaluate("window.__errs[0].message"))

    def test_media_policy_in_the_client(self):
        def img(url):
            self.apply([{"surfaceUpdate": {"surfaceId": "m", "components": [{"id": "r", "component": {"Image": {"url": {"literalString": url}}}}]}},
                        {"beginRendering": {"surfaceId": "m", "root": "r"}}])
        img("https://evil.example.com/pixel.gif?secret=1")
        self.assertIn("Image not shown", self.page.inner_text(".a2-blocked"))
        self.assertEqual(self.q(".t-surface img"), 0)
        self.assertIn("blocked", self.page.evaluate("window.__errs[0].message"))
        img("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
        self.assertEqual(self.q(".t-surface img"), 1)
        self.assertEqual(self.page.eval_on_selector(".t-surface img", "e => e.referrerPolicy"), "no-referrer")

    def test_validation_regexp_marks_bad_input(self):
        self.apply([{"surfaceUpdate": {"surfaceId": "v", "components": [{"id": "r", "component": {"TextField": {"label": {"literalString": "PIN"}, "validationRegexp": "^[0-9]{4}$"}}}]}},
                    {"beginRendering": {"surfaceId": "v", "root": "r"}}])
        self.page.fill(".a2-input", "12ab")
        self.assertTrue(self.page.eval_on_selector(".a2-input", "e => e.classList.contains('invalid')"))
        self.page.fill(".a2-input", "1234")
        self.assertFalse(self.page.eval_on_selector(".a2-input", "e => e.classList.contains('invalid')"))

    def test_helpers(self):
        r = self.page.evaluate("""() => ({
          csv: A2UI._test.toCSV([['a,b', '=1+1'], [1, 'x"y']]),
          scale: A2UI._test.niceScale(0, 87),
          axis: [A2UI._test.fmtAxis(1800000), A2UI._test.fmtAxis(25000), A2UI._test.fmtAxis(1200), A2UI._test.fmtAxis(7)],
          line: A2UI._test.chartSVG('line', {labels: ['a','b','c'], series: [{name:'S', values:[1,3,2]}]}).querySelectorAll('circle').length,
          cols: A2UI._test.chartSVG('column', {labels: ['a','b'], values: [5, -2]}).querySelectorAll('rect.a2-colbar').length,
          pie1: A2UI._test.chartSVG('pie', {labels: ['only'], values: [10]}).querySelectorAll('circle').length })""")
        self.assertEqual(r["csv"], '"a,b",\'=1+1\r\n1,"x""y"')
        self.assertEqual((r["scale"]["min"], r["scale"]["max"]), (0, 100))
        self.assertEqual(r["axis"], ["18 L", "25k", "1.2k", "7"])
        self.assertEqual((r["line"], r["cols"], r["pie1"]), (3, 2, 1))

    def test_all_26_components_render_without_errors(self):
        sys.path.insert(0, str(ROOT / "tests"))
        from test_a2ui_full import MINIMAL, one
        for name, (props, extra) in MINIMAL.items():
            msgs = json.loads(one(name, props, extra))
            self.apply(msgs)
            self.assertGreaterEqual(self.page.eval_on_selector(".t-surface", "e => e.children.length"), 1, name)
            self.assertEqual(self.q(".t-surface .a2-missing"), 0, name)


if __name__ == "__main__":
    unittest.main()
