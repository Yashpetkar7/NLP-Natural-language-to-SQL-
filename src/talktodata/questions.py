"""The five canonical assignment questions and their gold SQL.

These drive the mapping table (Deliverable 1), the notebook demos
(Deliverable 2), and the Phase B fallback when the local model is missing.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    key: str
    text: str
    gold_sql: str
    note: str


FIVE_QUESTIONS: list[Question] = [
    Question(
        key="q1_total_customers",
        text="How many customers do we have?",
        gold_sql="SELECT COUNT(*) AS total_customers FROM customers;",
        note="Simple count. All three phases should agree.",
    ),
    Question(
        key="q2_top_products",
        text="List the top 5 most expensive products.",
        gold_sql=(
            "SELECT name, price FROM products "
            "ORDER BY price DESC LIMIT 5;"
        ),
        note="Needs ORDER BY + LIMIT; tests the top/most heuristic warning.",
    ),
    Question(
        key="q3_total_revenue",
        text="What is the total revenue from all orders?",
        gold_sql="SELECT SUM(total_amount) AS total_revenue FROM orders;",
        note="Aggregation over orders.total_amount.",
    ),
    Question(
        key="q4_repeat_customers",
        text="How many repeat customers do we have?",
        gold_sql=(
            "SELECT COUNT(*) AS repeat_customers "
            "FROM customers WHERE is_repeat = 1;"
        ),
        note="Tests the is_repeat heuristic warning.",
    ),
    Question(
        key="q5_return_reasons",
        text="What are the most common return reasons?",
        gold_sql=(
            "SELECT reason, COUNT(*) AS times "
            "FROM returns GROUP BY reason ORDER BY times DESC;"
        ),
        note="Tests the returns-table heuristic warning.",
    ),
]


def gold_sql_for(text: str) -> str | None:
    """Best-effort exact/loose match of a question to its gold SQL."""
    norm = text.strip().lower().rstrip("?.")
    for q in FIVE_QUESTIONS:
        if q.text.strip().lower().rstrip("?.") == norm:
            return q.gold_sql
    return None
