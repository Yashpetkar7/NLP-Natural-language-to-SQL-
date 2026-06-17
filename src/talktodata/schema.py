"""Single source of truth for the database schema.

Both the guardrails (Phase C) and the prompt builder (Phase B) import from
here so there is exactly one definition of what tables and columns exist.
"""

from __future__ import annotations

# table -> ordered list of columns
SCHEMA: dict[str, list[str]] = {
    "customers": ["id", "name", "city", "signup_date", "is_repeat"],
    "products": ["id", "name", "category", "price"],
    "orders": ["id", "customer_id", "order_date", "total_amount", "city"],
    "order_items": ["id", "order_id", "product_id", "quantity"],
    "returns": ["id", "order_id", "reason", "return_date"],
}

# Foreign-key relationships, used for the schema tab and prompt context.
RELATIONSHIPS: list[tuple[str, str]] = [
    ("orders.customer_id", "customers.id"),
    ("order_items.order_id", "orders.id"),
    ("order_items.product_id", "products.id"),
    ("returns.order_id", "orders.id"),
]

# Plain-English glossary for non-technical reviewers.
GLOSSARY: dict[str, str] = {
    "customers": "People who signed up. is_repeat=1 means they ordered more than once.",
    "products": "Catalog of items we sell, each with a category and price.",
    "orders": "One row per placed order, with its date, total amount, and city.",
    "order_items": "Line items inside an order: which product and how many.",
    "returns": "Orders that were sent back, with a reason and return date.",
    "is_repeat": "Flag (0/1) marking a returning/loyal customer.",
    "total_amount": "Money value of an order in INR.",
    "quantity": "Number of units of a product within an order.",
}

# Indian cities and D2C categories used by the seeder; exposed for the UI.
CITIES: list[str] = [
    "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai",
    "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Surat",
]

CATEGORIES: list[str] = [
    "Skincare", "Haircare", "Wellness", "Apparel",
    "Home & Kitchen", "Snacks & Beverages", "Fragrances",
]


def all_tables() -> set[str]:
    return set(SCHEMA.keys())


def columns_for(table: str) -> list[str]:
    return SCHEMA.get(table, [])


def schema_prompt_block() -> str:
    """Compact schema string injected into the HF few-shot prompt."""
    lines = []
    for table, cols in SCHEMA.items():
        lines.append(f"{table}({', '.join(cols)})")
    rel = "; ".join(f"{a} -> {b}" for a, b in RELATIONSHIPS)
    return "\n".join(lines) + "\nRelationships: " + rel
