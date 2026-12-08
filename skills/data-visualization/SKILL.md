---
name: data-visualization
description: Use this skill when the answer is a table of records or numbers from the database and a chart, dashboard or table would help. It explains the fast show_data tool: which view and chart type to choose, how to pass columns, and how to add follow-up buttons.
---

# Data Visualization Skill

`show_data` turns the LATEST `run_sql_query` result into a chart, table or dashboard in one call. The numbers come from the
real rows, so you never retype them. It is much faster than writing A2UI JSON.

## Steps
1. Write ONE SQL query that returns exactly the columns you want to show (a label column + one or more numeric columns).
   Aggregate in SQL (GROUP BY, SUM, COUNT, AVG) and sort sensibly (ORDER BY ... DESC) with a sensible LIMIT (at most 20 rows for bar/column, 12 for pie).
2. Call `show_data` right after it:
   - `title`: a clear title, e.g. "Product stock by units"
   - `view`: `dashboard` (stat cards + chart + table tabs; best for overviews), `chart` (just the chart; when the user says chart/graph/plot), `table` (plain list)
   - `chart`: `bar` (horizontal bars, long labels, rankings), `column` (few categories side by side), `line` or `area` (change over time or an ordered sequence; several value columns = several lines),
     `pie` or `donut` (share of a whole, at most 8 slices, all values positive)
   - `label_column`: the category / x-axis column. `value_columns`: numeric column(s), comma separated
   - `unit`: short unit such as `units` or `Rs.`
   - `follow_ups`: 2-3 short questions separated by `|` (shown as buttons the user can press)
3. Then answer in 1-3 sentences using the facts returned by the tool (total, highest, lowest). Name the source (Database, table names).
   Do not repeat the table in text.

## Choosing well
- Compare categories -> `bar` or `column`. Over time -> `line` / `area`. Parts of a whole -> `pie` / `donut`.
- Dates stored as text (YYYY-MM-DD) sort correctly with ORDER BY, so a line chart over `order_date` works.
- If a result has no numeric column, use `view="table"`.
- If `show_data` returns ERROR, read the message (it lists the available columns), fix the arguments and call it again.

## Examples (tool arguments)
- "Show product stock as a chart": SQL `SELECT name, stock FROM products ORDER BY stock DESC`, then
  `show_data(title="Units in stock by product", view="chart", chart="bar", label_column="name", value_columns="stock", unit="units", follow_ups="Which products are out of stock?|Show prices instead")`
- "Compare average salary by department": SQL `SELECT department, ROUND(AVG(salary)) AS avg_salary FROM employees GROUP BY department ORDER BY avg_salary DESC`, then
  `show_data(title="Average salary by department", view="dashboard", chart="column", label_column="department", value_columns="avg_salary", unit="Rs.")`
- "Orders by status as a pie chart": SQL `SELECT status, COUNT(*) AS orders FROM orders GROUP BY status`, then
  `show_data(title="Orders by status", view="chart", chart="donut", label_column="status", value_columns="orders")`
- "Quantity ordered per day, as a line": SQL `SELECT order_date, SUM(quantity) AS units FROM orders GROUP BY order_date ORDER BY order_date`, then
  `show_data(title="Units ordered per day", view="chart", chart="line", label_column="order_date", value_columns="units")`
