"""Creates data/company.db with sample data (employees, products, customers, orders)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "company.db"

EMPLOYEES = [
    (1, "Aarav Sharma", "Engineering", "Senior Developer", 1800000, "2019-03-12", "Bengaluru"),
    (2, "Priya Reddy", "Engineering", "AI Engineer", 1600000, "2021-07-01", "Hyderabad"),
    (3, "Rahul Verma", "Engineering", "DevOps Engineer", 1400000, "2020-11-23", "Pune"),
    (4, "Sneha Iyer", "Sales", "Sales Manager", 1500000, "2018-05-14", "Mumbai"),
    (5, "Karthik Naidu", "Sales", "Sales Executive", 800000, "2022-01-10", "Anantapur"),
    (6, "Divya Menon", "HR", "HR Manager", 1300000, "2017-09-04", "Chennai"),
    (7, "Vikram Singh", "HR", "Recruiter", 700000, "2023-02-20", "Delhi"),
    (8, "Ananya Das", "Finance", "Finance Lead", 1700000, "2016-06-30", "Kolkata"),
    (9, "Rohit Kumar", "Finance", "Accountant", 750000, "2022-08-15", "Bengaluru"),
    (10, "Meera Joshi", "Support", "Support Lead", 1100000, "2019-12-01", "Pune"),
    (11, "Arjun Rao", "Support", "Support Agent", 600000, "2023-06-12", "Anantapur"),
    (12, "Lakshmi Prasad", "Engineering", "Intern", 360000, "2025-06-02", "Hyderabad"),
]

PRODUCTS = [
    (1, "ProBook 14 Laptop", "Laptop", 65000, 25),
    (2, "ProBook 16 Laptop", "Laptop", 89000, 8),
    (3, "UltraSlim Air Laptop", "Laptop", 72000, 0),
    (4, "Wireless Mouse", "Accessory", 800, 150),
    (5, "Mechanical Keyboard", "Accessory", 3500, 60),
    (6, "USB-C Dock", "Accessory", 6500, 12),
    (7, "27-inch 4K Monitor", "Monitor", 28000, 18),
    (8, "24-inch Monitor", "Monitor", 12000, 40),
    (9, "Antivirus Suite (1 yr)", "Software", 1500, 500),
    (10, "Office Suite License", "Software", 4500, 300),
]

CUSTOMERS = [
    (1, "TechNova Pvt Ltd", "Bengaluru"),
    (2, "GreenLeaf Traders", "Hyderabad"),
    (3, "Sunrise Schools", "Anantapur"),
    (4, "Blue Ocean Logistics", "Mumbai"),
    (5, "Kiran Medicals", "Chennai"),
    (6, "Orbit Startups Hub", "Pune"),
]

# (id, customer_id, product_id, quantity, order_date, status)
ORDERS = [
    (1, 1, 1, 10, "2026-09-02", "Delivered"),
    (2, 1, 4, 10, "2026-09-02", "Delivered"),
    (3, 2, 7, 4, "2026-09-10", "Delivered"),
    (4, 3, 8, 15, "2026-09-15", "Delivered"),
    (5, 3, 4, 20, "2026-09-15", "Delivered"),
    (6, 4, 2, 3, "2026-10-01", "Shipped"),
    (7, 4, 6, 3, "2026-10-01", "Shipped"),
    (8, 5, 9, 25, "2026-10-05", "Delivered"),
    (9, 5, 10, 25, "2026-10-05", "Refunded"),
    (10, 6, 1, 5, "2026-10-12", "Pending"),
    (11, 6, 5, 5, "2026-10-12", "Pending"),
    (12, 2, 3, 2, "2026-10-20", "Cancelled"),
    (13, 1, 7, 6, "2026-11-03", "Shipped"),
    (14, 3, 1, 8, "2026-11-08", "Pending"),
    (15, 4, 8, 10, "2026-11-12", "Delivered"),
    (16, 5, 5, 4, "2026-11-18", "Pending"),
    (17, 6, 2, 2, "2026-11-22", "Shipped"),
    (18, 2, 10, 12, "2026-11-25", "Delivered"),
]


def main() -> None:
    DB_PATH.parent.mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, department TEXT, role TEXT,
                                salary INTEGER, hire_date TEXT, city TEXT);
        CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER, stock INTEGER);
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, city TEXT);
        CREATE TABLE orders    (id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER,
                                quantity INTEGER, order_date TEXT, status TEXT);
        """
    )
    cur.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?)", EMPLOYEES)
    cur.executemany("INSERT INTO products VALUES (?,?,?,?,?)", PRODUCTS)
    cur.executemany("INSERT INTO customers VALUES (?,?,?)", CUSTOMERS)
    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", ORDERS)
    con.commit()
    con.close()
    print(f"Sample database created: {DB_PATH}")
    print(f"  employees={len(EMPLOYEES)} products={len(PRODUCTS)} customers={len(CUSTOMERS)} orders={len(ORDERS)}")


if __name__ == "__main__":
    main()
