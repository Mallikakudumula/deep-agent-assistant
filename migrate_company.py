
import sqlite3
from sqlalchemy import text
from db import engine

SQLITE_PATH = "data/company.db"

tables = {
    "employees": """
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY,
            name TEXT,
            department TEXT,
            role TEXT,
            salary INTEGER,
            hire_date TEXT,
            city TEXT
        )
    """,
    "products": """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT,
            category TEXT,
            price INTEGER,
            stock INTEGER
        )
    """,
    "customers": """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY,
            name TEXT,
            city TEXT
        )
    """,
    "orders": """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            product_id INTEGER,
            quantity INTEGER,
            order_date TEXT,
            status TEXT
        )
    """
}

connection = sqlite3.connect(SQLITE_PATH)
connection.row_factory = sqlite3.Row

try:
    with engine.begin() as pg:
        for table, create_sql in tables.items():
            pg.execute(text(create_sql))

            rows = connection.execute(
                f"SELECT * FROM {table}"
            ).fetchall()

            columns = rows[0].keys() if rows else []
            if not columns:
                print(f"{table}: no records to migrate")
                continue

            column_names = ", ".join(columns)
            placeholders = ", ".join(
                f":{column}" for column in columns
            )

            insert_sql = text(
                f"INSERT INTO {table} ({column_names}) "
                f"VALUES ({placeholders}) "
                f"ON CONFLICT (id) DO NOTHING"
            )

            pg.execute(
                insert_sql,
                [dict(row) for row in rows]
            )

            print(f"{table}: {len(rows)} records processed")

    print("Company database migration completed!")

finally:
    connection.close()
