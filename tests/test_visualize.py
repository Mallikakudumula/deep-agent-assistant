"""show_data: charts / tables / dashboards built from real SQL results."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import setup_data  # noqa: E402
from agent_tools import a2ui as A  # noqa: E402
from agent_tools import database as D  # noqa: E402
from agent_tools import visualize as V  # noqa: E402
from agent_tools import recorder  # noqa: E402
from agent_tools.recorder import pop_record  # noqa: E402


def comps_full(result):
    return [(c["id"], c) for m in result["messages"] if "surfaceUpdate" in m for c in m["surfaceUpdate"]["components"]]


def comps(result):
    return {c["id"]: c["component"] for m in result["messages"] if "surfaceUpdate" in m for c in m["surfaceUpdate"]["components"]}


class TestShowData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup_data.main()

    def setUp(self):
        A.reset_surfaces()
        D.reset_results()
        recorder.clear()

    tearDown = setUp

    def test_needs_a_query_first(self):
        self.assertIn("run_sql_query first", V.show_data("x"))

    def test_dashboard_uses_the_exact_rows(self):
        D.run_sql_query("SELECT name, stock FROM products ORDER BY stock DESC")
        out = V.show_data("Stock", "dashboard", "column", "name", "stock", "units", "Low stock only|Prices")
        self.assertTrue(out.startswith("OK"), out)
        self.assertIn("highest Antivirus Suite (1 yr) (500)", out)
        self.assertIn("lowest UltraSlim Air Laptop (0)", out)
        r = pop_record("show_data")
        c = comps(r)
        col = c["chart"]["ColumnChart"]
        self.assertEqual(col["values"], [r_[1] for r_ in D.get_result()["rows"]])
        self.assertEqual(col["labels"][0], "Antivirus Suite (1 yr)")
        self.assertEqual(col["unit"], "units")
        self.assertEqual(len(c["table"]["DataTable"]["rows"]), 10)
        self.assertEqual(c["st1"]["Stat"]["value"]["literalString"], "1113 units")
        self.assertIn("Tabs", c["tabs"])
        self.assertEqual([k for k in c if re.fullmatch(r"fu\d", k)], ["fu0", "fu1"])
        self.assertEqual(c["fu0"]["Button"]["action"], {"name": "follow_up", "context": [{"key": "question", "value": {"literalString": "Low stock only"}}]})
        self.assertEqual(r["surfaces"], ["view-%d" % int(r["surfaces"][0].split("-")[1])])

    def test_every_chart_type_validates(self):
        D.run_sql_query("SELECT order_date, SUM(quantity) AS units, COUNT(*) AS n FROM orders GROUP BY order_date ORDER BY order_date")
        for chart, kind in {"bar": "BarChart", "column": "ColumnChart", "line": "LineChart", "area": "LineChart", "pie": "PieChart", "donut": "PieChart"}.items():
            for view in ("chart", "dashboard"):
                r = V.show_data_data("T", view, chart, "order_date", "units")
                self.assertTrue(r["ok"], f"{chart}/{view}: {r['error']}")
                self.assertIn(kind, [list(x)[0] for x in comps(r).values()])
        r = V.show_data_data("Two lines", "chart", "line", "order_date", "units,n")
        self.assertEqual([s["name"] for s in comps(r)["chart"]["LineChart"]["series"]], ["Units", "N"])
        self.assertTrue(V.show_data_data("A", "chart", "area", "order_date", "units")["ok"])
        self.assertTrue(comps(V.show_data_data("A", "chart", "area", "order_date", "units"))["chart"]["LineChart"]["area"])
        self.assertTrue(comps(V.show_data_data("D", "chart", "donut", "order_date", "units"))["chart"]["PieChart"]["donut"])

    def test_automatic_column_choice(self):
        D.run_sql_query("SELECT id, name, price FROM products")
        c = comps(V.show_data_data("Prices", "chart", "bar"))["chart"]["BarChart"]
        self.assertEqual(c["values"][0], D.get_result()["rows"][0][2])  # skips the id column, uses price

    def test_table_view_and_no_numbers(self):
        D.run_sql_query("SELECT name, city FROM customers")
        r = V.show_data_data("Customers", "table")
        self.assertTrue(r["ok"])
        self.assertIn("DataTable", comps(r)["table"])
        self.assertFalse(V.show_data_data("Customers", "chart")["ok"])
        self.assertTrue(V.show_data_data("Customers", "dashboard")["ok"])  # degrades to stats + table

    def test_errors_are_helpful(self):
        D.run_sql_query("SELECT name, stock, price FROM products")
        self.assertIn("Columns: name, stock, price", V.show_data("x", "chart", "bar", "nope"))
        self.assertIn("numeric", V.show_data("x", "chart", "bar", "name", "name"))
        self.assertIn("view must be", V.show_data("x", "wall"))
        self.assertIn("chart must be", V.show_data("x", "chart", "radar"))
        D.run_sql_query("SELECT name, stock FROM products WHERE id = 999")
        self.assertIn("no rows", V.show_data("x"))
        D.run_sql_query("SELECT name, 0 - stock AS neg FROM products")
        self.assertIn("negative", V.show_data("x", "chart", "pie", "name", "neg"))

    def test_pie_groups_small_slices(self):
        D.run_sql_query("SELECT o.id, o.quantity FROM orders o ORDER BY o.id")  # 18 rows
        c = comps(V.show_data_data("P", "chart", "pie", "id", "quantity"))["chart"]["PieChart"]
        self.assertEqual(len(c["labels"]), 12)
        self.assertEqual(c["labels"][-1], "Other")
        self.assertEqual(sum(c["values"]), sum(r[1] for r in D.get_result()["rows"]))

    def test_old_interfaces_are_replaced_when_the_limit_is_reached(self):
        D.run_sql_query("SELECT name, stock FROM products")
        first = None
        for i in range(A.LIMITS["surfaces"] + 2):
            r = V.show_data_data(f"T{i}", "chart", "bar", "name", "stock")
            self.assertTrue(r["ok"], r["error"])
            first = first or r["surfaces"][0]
        live = [s["surfaceId"] for s in A.surfaces_summary()]
        self.assertEqual(len(live), A.LIMITS["surfaces"])
        self.assertNotIn(first, live)

    def test_currency_and_ratio_handling(self):
        self.assertEqual((V.with_unit("5", "Rs."), V.with_unit("5", "$"), V.with_unit("5", "units"), V.with_unit("5", "")), ("Rs. 5", "$5", "5 units", "5"))
        D.run_sql_query("SELECT department, ROUND(AVG(salary)) AS avg_salary, SUM(salary) AS payroll FROM employees GROUP BY department")
        labels = lambda r: [c["component"]["Stat"]["label"]["literalString"] for k, c in comps_full(r) if re.fullmatch(r"st\d", k)]  # noqa: E731
        avg = V.show_data_data("A", "dashboard", "bar", "department", "avg_salary", "Rs.")
        self.assertNotIn("Total avg salary", labels(avg))           # a sum of averages means nothing
        self.assertTrue(any(s.startswith("Rs. ") for s in [c["component"]["Stat"]["value"]["literalString"] for k, c in comps_full(avg) if re.fullmatch(r"st\d", k) and "Rows" not in c["component"]["Stat"]["label"]["literalString"]]))
        pay = V.show_data_data("P", "dashboard", "bar", "department", "payroll", "Rs.")
        self.assertIn("Total payroll", labels(pay))
        self.assertNotIn("total", V.show_data("A", "dashboard", "bar", "department", "avg_salary"))

    def test_titles_are_not_duplicated(self):
        D.run_sql_query("SELECT name, stock FROM products")
        chart = comps(V.show_data_data("Stock levels", "chart", "bar", "name", "stock"))
        self.assertNotIn("title", chart)                              # the chart itself carries the title
        self.assertEqual(chart["chart"]["BarChart"]["title"]["literalString"], "Stock levels")
        table = comps(V.show_data_data("All products", "table"))
        self.assertEqual(table["table"]["DataTable"]["title"]["literalString"], "All products")
        dash = comps(V.show_data_data("Overview", "dashboard", "bar", "name", "stock"))
        self.assertEqual(dash["title"]["Text"]["text"]["literalString"], "Overview")
        self.assertEqual(dash["chart"]["BarChart"]["title"]["literalString"], "Stock")

    def test_number_format(self):
        self.assertEqual((V.fmt(1800000), V.fmt(999), V.fmt(12345.678), V.fmt(2.5), V.fmt(4.0), V.fmt(-250000)), ("18,00,000", "999", "12,345.68", "2.5", "4", "-2,50,000"))

    def test_follow_ups_can_be_pressed(self):
        D.run_sql_query("SELECT name, stock FROM products")
        r = V.show_data_data("T", "chart", "bar", "name", "stock", follow_ups="Show prices|Show pending orders|a|b")
        sid = r["surfaces"][0]
        act = A.resolve_action({"surfaceId": sid, "sourceComponentId": "fu0", "name": "follow_up", "context": {"question": "Show prices"}})
        self.assertTrue(act["ok"], act["error"])
        self.assertEqual(act["label"], "Show prices")
        self.assertIn("fu2", comps(r))
        self.assertNotIn("fu3", comps(r))  # at most three


if __name__ == "__main__":
    unittest.main()
