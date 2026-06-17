"""Tests for the Phase C guardrails.

Run with:  pytest
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from talktodata.guardrails import (
    FORBIDDEN_KEYWORDS,
    intent_warnings,
    validate_sql,
)


# --------------------------- allowed queries ------------------------------
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT COUNT(*) FROM customers;",
        "SELECT name, price FROM products ORDER BY price DESC LIMIT 5",
        "WITH t AS (SELECT * FROM orders) SELECT COUNT(*) FROM t",
        "select reason, count(*) from returns group by reason",
        "SELECT o.id FROM orders o JOIN customers c ON o.customer_id = c.id",
    ],
)
def test_valid_select_passes(sql):
    result = validate_sql(sql)
    assert result.ok, result.errors


# ------------------------- destructive blocked ----------------------------
@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE customers;",
        "DELETE FROM orders;",
        "UPDATE products SET price = 0;",
        "INSERT INTO customers VALUES (1, 'x', 'y', 'z', 0);",
        "ALTER TABLE orders ADD COLUMN x INT;",
        "TRUNCATE TABLE returns;",
        "REPLACE INTO products VALUES (1,'a','b',1);",
        "CREATE TABLE hack (id INT);",
        "ATTACH DATABASE 'other.db' AS o;",
        "DETACH DATABASE o;",
        "VACUUM;",
        "PRAGMA table_info(customers);",
    ],
)
def test_destructive_blocked(sql):
    result = validate_sql(sql)
    assert result.blocked
    assert result.errors


def test_every_forbidden_keyword_is_blocked():
    for kw in FORBIDDEN_KEYWORDS:
        sql = f"{kw} something"
        assert validate_sql(sql).blocked


# ------------------------- structural blocks ------------------------------
def test_multiple_statements_blocked():
    assert validate_sql("SELECT 1; SELECT 2;").blocked


def test_empty_blocked():
    assert validate_sql("   ").blocked
    assert validate_sql(None).blocked


def test_non_select_blocked():
    assert validate_sql("EXPLAIN SELECT * FROM customers").blocked


# --------------------- unknown tables / columns ---------------------------
def test_unknown_table_blocked():
    result = validate_sql("SELECT * FROM secret_table")
    assert result.blocked
    assert any("Unknown table" in e for e in result.errors)


def test_unknown_qualified_column_blocked():
    result = validate_sql("SELECT customers.ssn FROM customers")
    assert result.blocked
    assert any("Unknown column" in e for e in result.errors)


def test_known_qualified_column_ok():
    assert validate_sql("SELECT customers.name FROM customers").ok


# -------- forbidden word inside a string literal must NOT block ----------
def test_keyword_inside_string_literal_allowed():
    sql = "SELECT reason FROM returns WHERE reason = 'please DELETE me'"
    assert validate_sql(sql).ok


# --------------------------- intent warnings ------------------------------
def test_repeat_warning():
    w = intent_warnings(
        "How many repeat customers?", "SELECT COUNT(*) FROM customers"
    )
    assert any("repeat" in x.lower() for x in w)


def test_repeat_no_warning_when_filtered():
    w = intent_warnings(
        "How many repeat customers?",
        "SELECT COUNT(*) FROM customers WHERE is_repeat = 1",
    )
    assert not any("repeat" in x.lower() for x in w)


def test_date_warning():
    w = intent_warnings(
        "How many orders last week?", "SELECT COUNT(*) FROM orders"
    )
    assert any("date" in x.lower() for x in w)


def test_returns_warning():
    w = intent_warnings(
        "How many returns did we get?", "SELECT COUNT(*) FROM orders"
    )
    assert any("returns" in x.lower() for x in w)


def test_top_without_orderby_warning():
    w = intent_warnings(
        "Top 5 products", "SELECT name FROM products"
    )
    assert any("top" in x.lower() or "order by" in x.lower() for x in w)


def test_top_with_orderby_no_warning():
    w = intent_warnings(
        "Top 5 products",
        "SELECT name FROM products ORDER BY price DESC LIMIT 5",
    )
    assert not any("ORDER BY" in x for x in w)
