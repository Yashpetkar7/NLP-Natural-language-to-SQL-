"""SQLite database creation and deterministic seeding.

The seed uses a fixed random seed so every run produces identical data,
which keeps the notebook's PREDICT -> RUN -> RECORD numbers stable.
"""

from __future__ import annotations

import os
import random
import sqlite3
from datetime import date, timedelta

from .schema import CATEGORIES, CITIES

DEFAULT_DB_PATH = os.environ.get("TALKTODATA_DB", "talktodata.db")

# Deterministic counts required by the assignment.
N_CUSTOMERS = 60
N_PRODUCTS = 25
N_ORDERS = 200
N_ORDER_ITEMS = 400
N_RETURNS = 40

SEED = 42

# Reference "today" so date math in the seed is reproducible regardless of
# when the script is actually run.
REFERENCE_TODAY = date(2026, 6, 17)

_FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna",
    "Ishaan", "Ananya", "Diya", "Aadhya", "Saanvi", "Pari", "Myra", "Anika",
    "Navya", "Riya", "Kiara", "Aisha", "Rohan", "Kabir", "Dev", "Neha",
    "Priya", "Sneha", "Karan", " Amit".strip(),
]
_LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Reddy", "Nair", "Iyer", "Gupta", "Singh",
    "Mehta", "Bose", "Rao", "Chopra", "Malhotra", "Banerjee", "Kapoor",
]

_PRODUCT_WORDS = {
    "Skincare": ["Vitamin C Serum", "Day Cream", "Face Wash", "Sunscreen", "Night Gel"],
    "Haircare": ["Onion Shampoo", "Hair Oil", "Conditioner", "Hair Serum"],
    "Wellness": ["Protein Powder", "Multivitamin", "Sleep Gummies", "Apple Cider Vinegar"],
    "Apparel": ["Cotton Tee", "Joggers", "Hoodie", "Socks Pack"],
    "Home & Kitchen": ["Steel Bottle", "Spice Box", "Ceramic Mug"],
    "Snacks & Beverages": ["Trail Mix", "Cold Brew", "Protein Bar"],
    "Fragrances": ["Eau de Parfum", "Body Mist", "Roll-on Perfume"],
}


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _create_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS returns;
        DROP TABLE IF EXISTS order_items;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS customers;

        CREATE TABLE customers (
            id          INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            city        TEXT NOT NULL,
            signup_date TEXT NOT NULL,
            is_repeat   INTEGER NOT NULL
        );

        CREATE TABLE products (
            id       INTEGER PRIMARY KEY,
            name     TEXT NOT NULL,
            category TEXT NOT NULL,
            price    REAL NOT NULL
        );

        CREATE TABLE orders (
            id           INTEGER PRIMARY KEY,
            customer_id  INTEGER NOT NULL REFERENCES customers(id),
            order_date   TEXT NOT NULL,
            total_amount REAL NOT NULL,
            city         TEXT NOT NULL
        );

        CREATE TABLE order_items (
            id         INTEGER PRIMARY KEY,
            order_id   INTEGER NOT NULL REFERENCES orders(id),
            product_id INTEGER NOT NULL REFERENCES products(id),
            quantity   INTEGER NOT NULL
        );

        CREATE TABLE returns (
            id          INTEGER PRIMARY KEY,
            order_id    INTEGER NOT NULL REFERENCES orders(id),
            reason      TEXT NOT NULL,
            return_date TEXT NOT NULL
        );
        """
    )


def _seed(conn: sqlite3.Connection) -> None:
    rng = random.Random(SEED)

    # --- customers ---
    customers = []
    for cid in range(1, N_CUSTOMERS + 1):
        name = f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"
        city = rng.choice(CITIES)
        signup = REFERENCE_TODAY - timedelta(days=rng.randint(30, 720))
        is_repeat = 1 if rng.random() < 0.4 else 0
        customers.append((cid, name, city, signup.isoformat(), is_repeat))
    conn.executemany(
        "INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers
    )

    # --- products ---
    products = []
    for pid in range(1, N_PRODUCTS + 1):
        category = CATEGORIES[(pid - 1) % len(CATEGORIES)]
        base = rng.choice(_PRODUCT_WORDS[category])
        name = f"{base} #{pid}"
        price = round(rng.uniform(199, 2999), 2)
        products.append((pid, name, category, price))
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)

    # --- orders ---
    orders = []
    for oid in range(1, N_ORDERS + 1):
        customer_id = rng.randint(1, N_CUSTOMERS)
        cust_city = customers[customer_id - 1][2]
        order_date = REFERENCE_TODAY - timedelta(days=rng.randint(0, 365))
        total = round(rng.uniform(299, 8999), 2)
        orders.append((oid, customer_id, order_date.isoformat(), total, cust_city))
    conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", orders)

    # --- order_items ---
    order_items = []
    for iid in range(1, N_ORDER_ITEMS + 1):
        order_id = rng.randint(1, N_ORDERS)
        product_id = rng.randint(1, N_PRODUCTS)
        quantity = rng.randint(1, 5)
        order_items.append((iid, order_id, product_id, quantity))
    conn.executemany(
        "INSERT INTO order_items VALUES (?, ?, ?, ?)", order_items
    )

    # --- returns ---
    reasons = [
        "Damaged in transit", "Wrong item", "Did not like", "Late delivery",
        "Size issue", "Changed mind", "Defective product",
    ]
    returns = []
    used_orders = rng.sample(range(1, N_ORDERS + 1), N_RETURNS)
    for rid, order_id in enumerate(used_orders, start=1):
        order_date = date.fromisoformat(orders[order_id - 1][2])
        ret_date = order_date + timedelta(days=rng.randint(1, 20))
        returns.append((rid, order_id, rng.choice(reasons), ret_date.isoformat()))
    conn.executemany("INSERT INTO returns VALUES (?, ?, ?, ?)", returns)

    conn.commit()


def build_database(db_path: str = DEFAULT_DB_PATH, force: bool = False) -> str:
    """Create and seed the database. Returns the db path.

    If the file already exists and force is False, it is left untouched so
    repeated Streamlit reruns do not rebuild on every interaction.
    """
    if os.path.exists(db_path) and not force:
        return db_path
    conn = get_connection(db_path)
    try:
        _create_tables(conn)
        _seed(conn)
    finally:
        conn.close()
    return db_path


def ensure_database(db_path: str = DEFAULT_DB_PATH) -> str:
    return build_database(db_path, force=False)


if __name__ == "__main__":
    path = build_database(force=True)
    print(f"Built and seeded database at: {path}")
