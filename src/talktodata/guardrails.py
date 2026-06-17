"""Phase C: safety guardrails + heuristic intent warnings.

Two independent layers:

1. validate_sql()   -- hard blocks. Refuses anything that is not a single
                       read-only SELECT/WITH query over known tables/columns.
2. intent_warnings() -- soft warnings. Flags likely mismatches between what
                       the user asked and what the SQL actually does. These
                       never block; they prompt the human to look closer.

The hard blocks are the trust mechanism. The soft warnings are what catch the
"valid-looking but wrong" SQL that the CEO memo is about.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schema import SCHEMA, all_tables, columns_for

# Operations that change data or schema -- always blocked.
FORBIDDEN_KEYWORDS = [
    "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE",
    "REPLACE", "CREATE", "ATTACH", "DETACH", "VACUUM", "PRAGMA",
]


@dataclass
class ValidationResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    normalized_sql: str | None = None

    @property
    def blocked(self) -> bool:
        return not self.ok


def _strip_comments_and_strings(sql: str) -> str:
    """Remove -- and /* */ comments and string literals.

    Keyword scanning then can't be fooled by a forbidden word that only
    appears inside a quoted string or a comment.
    """
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"'(?:[^']|'')*'", " 'STR' ", sql)
    sql = re.sub(r'"(?:[^"]|"")*"', ' "ID" ', sql)
    return sql


def validate_sql(sql: str) -> ValidationResult:
    """Hard safety validation. Returns ValidationResult(ok=...)."""
    errors: list[str] = []

    if sql is None or not sql.strip():
        return ValidationResult(False, ["Empty SQL: nothing to run."])

    raw = sql.strip().rstrip(";").strip()
    scan = _strip_comments_and_strings(raw)

    # 1. Single statement only -- reject stacked queries.
    #    (a trailing semicolon was already stripped above)
    if ";" in scan.strip():
        errors.append("Multiple statements are not allowed; submit one query.")

    # 2. Must start with SELECT or WITH.
    first = re.match(r"\s*([a-zA-Z]+)", scan)
    first_kw = first.group(1).upper() if first else ""
    if first_kw not in {"SELECT", "WITH"}:
        errors.append(
            f"Only read-only SELECT/WITH queries are allowed (found '{first_kw or '?'}')."
        )

    # 3. No forbidden keywords anywhere (word-boundary match).
    upper = scan.upper()
    for kw in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{kw}\b", upper):
            errors.append(f"Blocked keyword '{kw}': destructive/schema-modifying operation.")

    # 4. Unknown table names. CTE names defined by WITH count as known.
    cte_names = _cte_names(scan)
    used_tables = _referenced_tables(scan)
    known = all_tables() | cte_names
    unknown_tables = sorted(used_tables - known)
    if unknown_tables:
        errors.append(f"Unknown table(s): {', '.join(unknown_tables)}.")

    # 5. Unknown qualified columns (table.column form only -- bare columns are
    #    hard to attribute without a full parser, so we check what we can).
    for table, col in _qualified_columns(scan):
        if table in all_tables() and col not in columns_for(table):
            errors.append(f"Unknown column '{table}.{col}'.")
        # If 'table' is an alias or CTE name, we can't resolve it here; skip.

    ok = not errors
    return ValidationResult(ok, errors, normalized_sql=raw if ok else None)


def _referenced_tables(scan: str) -> set[str]:
    """Tables appearing after FROM or JOIN."""
    found = set()
    for m in re.finditer(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", scan, re.IGNORECASE):
        found.add(m.group(1).lower())
    return found


def _cte_names(scan: str) -> set[str]:
    """Names introduced by a WITH clause: `WITH x AS (...)`, `, y AS (...)`."""
    names = set()
    for m in re.finditer(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", scan, re.IGNORECASE):
        names.add(m.group(1).lower())
    return names


def _qualified_columns(scan: str) -> list[tuple[str, str]]:
    """All table.column references (lowercased)."""
    pairs = []
    for m in re.finditer(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)", scan):
        pairs.append((m.group(1).lower(), m.group(2).lower()))
    return pairs


# --------------------------------------------------------------------------
# Soft heuristic warnings
# --------------------------------------------------------------------------

def intent_warnings(question: str, sql: str) -> list[str]:
    """Non-blocking warnings about likely question/SQL mismatches."""
    warnings: list[str] = []
    q = (question or "").lower()
    s = (sql or "").lower()

    if _has(q, "repeat", "loyal", "returning customer") and not (
        "is_repeat" in s and "customers" in s
    ):
        warnings.append(
            "Question mentions repeat customers, but the SQL does not filter "
            "customers.is_repeat. Double-check it is really counting repeat customers."
        )

    if _has(q, "last week", "yesterday", "last month", "this month", "today", "recent") \
            and not _has(s, "date", "between", ">=", "<=", "strftime", "julianday"):
        warnings.append(
            "Question mentions a time period, but the SQL has no date filter. "
            "It may be returning all rows regardless of date."
        )

    if _has(q, "return", "returned", "refund") and "returns" not in s:
        warnings.append(
            "Question mentions returns, but the SQL does not query the returns table."
        )

    if _has(q, "top", "most", "highest", "largest", "biggest", "best") and not _has(
        s, "order by", "limit"
    ):
        warnings.append(
            "Question asks for top/most/highest, but the SQL has no ORDER BY or LIMIT. "
            "The ranking may be missing."
        )

    return warnings


def _has(text: str, *substrings: str) -> bool:
    return any(sub in text for sub in substrings)
