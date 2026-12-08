"""Run:  python -m unittest discover -s tests -v      (no API key, no internet needed)"""
import http.server
import os
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import setup_data  # noqa: E402
from agent_tools import database as D  # noqa: E402
from agent_tools import documents as X  # noqa: E402
from agent_tools import web as W  # noqa: E402
from agent_tools.recorder import pop_record  # noqa: E402


class TestDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup_data.main()

    def test_schema_discovery(self):
        t = {x["name"]: x for x in D.list_tables_data()["tables"]}
        self.assertEqual(set(t), {"employees", "products", "customers", "orders"})
        self.assertEqual(t["employees"]["rows"], 12)
        s = D.describe_table_data("orders")
        self.assertTrue(s["ok"])
        self.assertIn("status", [c["name"] for c in s["columns"]])
        self.assertFalse(D.describe_table_data("nope")["ok"])
        self.assertFalse(D.describe_table_data('orders"; DROP TABLE orders; --')["ok"])

    def test_select_works(self):
        r = D.run_sql_query_data("SELECT name FROM employees ORDER BY salary DESC LIMIT 1")
        self.assertTrue(r["ok"])
        self.assertEqual(r["rows"][0][0], "Aarav Sharma")

    def test_writes_are_blocked(self):
        for bad in ["DROP TABLE employees", "DELETE FROM orders", "UPDATE employees SET salary=1", "INSERT INTO customers VALUES (9,'x','y')",
                    "SELECT 1; DROP TABLE employees", "PRAGMA table_info(orders)", "", "/* hi */ DELETE FROM orders"]:
            self.assertFalse(D.run_sql_query_data(bad)["ok"], bad)
        self.assertEqual(D.list_tables_data()["tables"][1]["rows"], 12)  # data untouched

    def test_keywords_inside_text_are_fine(self):
        self.assertTrue(D.run_sql_query_data("SELECT * FROM employees WHERE name = 'drop'")["ok"])

    def test_sql_error_is_reported(self):
        self.assertIn("SQL error", D.run_sql_query_data("SELECT * FROM missing")["error"])

    def test_results_memory_and_schema_brief(self):
        D.reset_results()
        self.assertIsNone(D.get_result())
        D.run_sql_query("SELECT name FROM employees LIMIT 2")
        first = D.get_result()
        D.run_sql_query("SELECT name FROM products LIMIT 3")
        self.assertEqual(len(D.get_result()["rows"]), 3)
        self.assertEqual(D.get_result(first["id"])["sql"], first["sql"])
        self.assertIsNone(D.get_result(9999))
        self.assertIn("[result id", D.run_sql_query("SELECT 1 AS x"))
        brief = D.schema_brief()
        for needle in ("- employees (12 rows)", "department TEXT {Engineering", "status TEXT {", "- products (10 rows)"):
            self.assertIn(needle, brief)
        self.assertNotIn("name TEXT {", brief)  # free-text names are not listed as enumerations

    def test_text_output_and_recorder(self):
        from agent_tools import recorder
        recorder.clear()
        out = D.run_sql_query("SELECT COUNT(*) AS n FROM employees")
        self.assertIn("12", out)
        self.assertEqual(pop_record("run_sql_query")["rows"][0][0], 12)


class TestDocuments(unittest.TestCase):
    def test_formats_loaded(self):
        names = {d["name"]: d for d in X.list_documents_data()["documents"]}
        for f in ("employee_handbook.pdf", "it_security_policy.docx", "leave_policy.md"):
            self.assertIn(f, names)
            self.assertGreater(names[f]["sections"], 0)

    def test_bm25_ranking(self):
        top = lambda q: X.bm25_rank(q, 1)[0]  # noqa: E731
        self.assertEqual(top("probation period")["file"], "employee_handbook.pdf")
        self.assertEqual(top("password rules")["file"], "it_security_policy.docx")
        self.assertEqual(top("sick leave days")["location"], "Sick Leave")
        self.assertEqual(top("notice period")["location"], "Page 1 > Notice Period")
        self.assertEqual(top("response time critical incident")["location"], "Table 1")  # table inside the Word file

    def test_no_match(self):
        self.assertEqual(X.bm25_rank("cafeteria menu friday"), [])
        self.assertEqual(X.bm25_rank("   "), [])

    def test_read_document_and_traversal(self):
        d = X.read_document_data("it_security_policy.docx")
        self.assertTrue(d["ok"])
        self.assertIn("12 characters", d["text"])
        self.assertFalse(X.read_document_data("../setup_data.py")["ok"])
        self.assertFalse(X.read_document_data("missing.pdf")["ok"])

    def test_new_upload_is_searched_immediately(self):
        p = X.DOCS_DIR / "zz_test_parking.txt"
        p.write_text("Parking Policy\n\nVisitor parking is on level one and limited to 4 hours.\n")
        try:
            self.assertEqual(X.bm25_rank("visitor parking hours", 1)[0]["file"], "zz_test_parking.txt")
        finally:
            p.unlink()
        self.assertEqual(X.bm25_rank("visitor parking hours", 1), [])


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/page":
            body = (b"<html><head><title>Test Page</title><style>.x{}</style></head><body><nav>MENU</nav>"
                    b"<h1>Hello</h1><p>Deep agents are <b>useful</b>.</p><script>bad()</script></body></html>")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        else:
            body = b"%PDF"; self.send_response(200); self.send_header("Content-Type", "application/pdf")
        self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


DDG_SAMPLE = '''<div class="result"><h2><a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa&amp;rut=1">Example <b>A</b></a></h2>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">First &amp; best snippet</a></div>
<div class="result"><a class="result__a" href="https://example.org/b">Second</a><a class="result__snippet" href="x">Another snippet</a></div>'''


class TestWeb(unittest.TestCase):
    def test_parse_duckduckgo(self):
        r = W.parse_ddg_html(DDG_SAMPLE)
        self.assertEqual([x["url"] for x in r], ["https://example.com/a", "https://example.org/b"])
        self.assertEqual(r[0]["title"], "Example A")
        self.assertEqual(r[0]["snippet"], "First & best snippet")

    def test_parse_wikipedia(self):
        r = W.parse_wikipedia({"query": {"search": [{"title": "Deep learning", "snippet": "a <span class=\"x\">method</span> &amp; more"}]}})
        self.assertEqual(r[0]["url"], "https://en.wikipedia.org/wiki/Deep_learning")
        self.assertEqual(r[0]["snippet"], "a method & more")

    def test_html_to_text(self):
        title, text = W.html_to_text("<html><head><title> T </title></head><body><nav>x</nav><p>One</p><script>no()</script><p>Two</p></body></html>")
        self.assertEqual(title, "T")
        self.assertEqual(text.split(), ["One", "Two"])

    def test_private_urls_blocked(self):
        os.environ.pop("ALLOW_PRIVATE_URLS", None)
        for u in ["http://127.0.0.1/", "http://localhost:5000/", "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://x.com"]:
            self.assertFalse(W.check_public_url(u)[0], u)
        self.assertFalse(W.fetch_webpage_data("http://127.0.0.1:9/")["ok"])

    def test_fetch_webpage_real_http(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        os.environ["ALLOW_PRIVATE_URLS"] = "1"
        try:
            base = f"http://127.0.0.1:{srv.server_port}"
            d = W.fetch_webpage_data(base + "/page")
            self.assertTrue(d["ok"])
            self.assertEqual(d["title"], "Test Page")
            self.assertIn("Deep agents are useful.", d["text"])
            self.assertNotIn("bad()", d["text"])
            self.assertNotIn("MENU", d["text"])
            self.assertFalse(W.fetch_webpage_data(base + "/file.pdf")["ok"])  # unsupported type
        finally:
            os.environ.pop("ALLOW_PRIVATE_URLS", None)
            srv.shutdown()

    def test_results_are_cached(self):
        W.clear_cache()
        calls = []
        orig = W.http_get
        W.http_get = lambda *a, **k: (calls.append(1), (DDG_SAMPLE, "text/html", "x"))[1]
        try:
            first = W.web_search_data("cache me")
            second = W.web_search_data("Cache Me ")
        finally:
            W.http_get = orig
        self.assertTrue(first["ok"] and not first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(len(calls), 1)

    def test_failures_are_cached_briefly(self):
        W.clear_cache()
        calls = []
        orig = W.http_get
        W.http_get = lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(OSError("offline")))[1]
        try:
            W.web_search_data("offline question")
            W.web_search_data("offline question")
        finally:
            W.http_get = orig
        self.assertEqual(len(calls), 2)  # DuckDuckGo + Wikipedia once; the repeat did not hit the network again

    def test_search_reports_failure_without_inventing_results(self):
        os.environ["ALLOW_PRIVATE_URLS"] = "0"
        orig = W.http_get
        W.http_get = lambda *a, **k: (_ for _ in ()).throw(OSError("no internet"))
        try:
            d = W.web_search_data("anything")
        finally:
            W.http_get = orig
        self.assertFalse(d["ok"])
        self.assertEqual(d["results"], [])
        self.assertIn("unavailable", d["error"])


if __name__ == "__main__":
    unittest.main()
