---
name: database-search
description: Use this skill for questions about structured company data - employees, salaries, departments, products, prices, stock, customers, orders and sales. It explains how to discover the schema and write safe SQL with list_tables, describe_table and run_sql_query.
---

# Database Search Skill

## When to use
Questions that need numbers or records: who/how many/which employees, salaries, product prices and stock,
customers, order status, revenue and totals.

## Steps
1. Call `list_tables` to see the tables and columns. Do not guess table or column names.
2. If a column's meaning or allowed values are unclear, call `describe_table` for that table (it shows sample rows).
3. Write ONE read-only `SELECT` for `run_sql_query`:
   - Join tables for readable names (orders -> customers, products).
   - Use `GROUP BY`, `ORDER BY`, `LIMIT` for rankings and totals.
   - Revenue means quantity * price and normally excludes Cancelled and Refunded orders; say which you used.
4. If the tool returns an error, read it, fix the query and retry once.
5. If no rows come back, say that no matching records exist. Never invent values.
6. Mention that the facts come from the Database and which tables were used.

## Safety
Only SELECT is allowed. If the user asks to change or delete data, refuse politely and do not call any tool.
