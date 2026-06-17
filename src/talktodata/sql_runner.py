"""Execute validated read-only SQL and return rows as a DataFrame.

This module re-validates with the guardrails immediately before executing,
so even direct callers cannot bypass the safety layer.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .database import DEFAULT_DB_PATH, ensure_database, get_connection
from .guardrails import ValidationResult, validate_sql


@dataclass
class RunResult:
    ok: bool
    dataframe: pd.DataFrame | None = None
    error: str | None = None
    validation: ValidationResult | None = None


def run_sql(sql: str, db_path: str = DEFAULT_DB_PATH) -> RunResult:
    """Re-check guardrails, then execute. Never runs unvalidated SQL."""
    validation = validate_sql(sql)
    if not validation.ok:
        return RunResult(
            ok=False,
            error="Guardrails blocked execution: " + "; ".join(validation.errors),
            validation=validation,
        )

    ensure_database(db_path)
    conn = get_connection(db_path)
    try:
        df = pd.read_sql_query(validation.normalized_sql, conn)
        return RunResult(ok=True, dataframe=df, validation=validation)
    except Exception as exc:  # noqa: BLE001 - surface SQL errors to the UI
        return RunResult(ok=False, error=str(exc), validation=validation)
    finally:
        conn.close()
