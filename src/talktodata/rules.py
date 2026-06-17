"""Phase A: rule-based, keyword-driven NL-to-SQL translation.

These are intentionally simple hand-written rules. They are fast, fully
transparent, and never hallucinate a column that does not exist -- but they
are brittle and only cover phrasing we anticipated. The point of Phase A is
to contrast that brittleness with the transformer in Phase B.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class RuleResult:
    sql: str | None
    matched_rule: str | None
    confidence: float


def _has(text: str, *words: str) -> bool:
    return any(w in text for w in words)


def translate(question: str) -> RuleResult:
    """Translate a natural-language question into SQL using keyword rules.

    Returns a RuleResult; sql is None when nothing matched.
    """
    q = question.strip().lower()

    # --- repeat customers (check before generic customer count) ---
    if _has(q, "repeat", "returning", "loyal") and _has(q, "customer", "customers"):
        return RuleResult(
            "SELECT COUNT(*) AS repeat_customers FROM customers WHERE is_repeat = 1;",
            "repeat_customers",
            0.9,
        )

    # --- customers in a city ---
    city_match = re.search(r"customers? in ([a-z ]+)", q)
    if city_match and _has(q, "list", "show", "which", "who"):
        city = city_match.group(1).strip().title()
        return RuleResult(
            f"SELECT id, name, city FROM customers WHERE city = '{city}';",
            "customers_in_city",
            0.7,
        )

    # --- count customers ---
    if _has(q, "how many", "number of", "count") and _has(q, "customer", "customers"):
        return RuleResult(
            "SELECT COUNT(*) AS total_customers FROM customers;",
            "count_customers",
            0.85,
        )

    # --- count orders ---
    if _has(q, "how many", "number of", "count") and _has(q, "order", "orders"):
        return RuleResult(
            "SELECT COUNT(*) AS total_orders FROM orders;",
            "count_orders",
            0.85,
        )

    # --- total revenue / sales ---
    if _has(q, "revenue", "sales", "total amount", "total spent", "income"):
        return RuleResult(
            "SELECT SUM(total_amount) AS total_revenue FROM orders;",
            "total_revenue",
            0.8,
        )

    # --- top / most expensive products ---
    if _has(q, "expensive", "costliest", "highest price", "priciest") or (
        _has(q, "top", "most") and _has(q, "product", "products")
    ):
        n = _extract_limit(q, default=5)
        return RuleResult(
            f"SELECT name, price FROM products ORDER BY price DESC LIMIT {n};",
            "top_expensive_products",
            0.75,
        )

    # --- return reasons ---
    if _has(q, "return", "returns", "returned") and _has(q, "reason", "reasons", "why"):
        return RuleResult(
            "SELECT reason, COUNT(*) AS times FROM returns "
            "GROUP BY reason ORDER BY times DESC;",
            "return_reasons",
            0.8,
        )

    # --- count returns ---
    if _has(q, "how many", "number of", "count") and _has(q, "return", "returns"):
        return RuleResult(
            "SELECT COUNT(*) AS total_returns FROM returns;",
            "count_returns",
            0.8,
        )

    # --- products by category ---
    cat_match = re.search(r"(?:category|in) ([a-z& ]+) products?", q)
    if _has(q, "product", "products") and _has(q, "category"):
        return RuleResult(
            "SELECT category, COUNT(*) AS products FROM products "
            "GROUP BY category ORDER BY products DESC;",
            "products_by_category",
            0.6,
        )

    # No rule matched.
    return RuleResult(None, None, 0.0)


def _extract_limit(text: str, default: int = 5) -> int:
    m = re.search(r"\btop\s+(\d+)\b", text) or re.search(r"\b(\d+)\s+most\b", text)
    if m:
        try:
            return max(1, min(100, int(m.group(1))))
        except ValueError:
            pass
    return default
