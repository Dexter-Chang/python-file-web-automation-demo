"""SQLite loading and SQL validation for cleaned records.

The cleaning pipeline removes duplicates inside a single run. This module adds
the missing piece for repeated runs: records are loaded into a table keyed by
email, so loading the same batch twice leaves the table unchanged.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHECKS_FILE = PROJECT_ROOT / "sql" / "validation_checks.sql"

KEY_COLUMN = "email"
CONTENT_COLUMNS = ["name", "phone", "date", "company", "status", "amount"]
REQUIRED_COLUMNS = [KEY_COLUMN, "name", "phone", "date"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS load_runs (
    run_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    loaded_at TEXT    NOT NULL,
    rows_in   INTEGER NOT NULL,
    inserted  INTEGER NOT NULL,
    updated   INTEGER NOT NULL,
    unchanged INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    email               TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    phone               TEXT NOT NULL,
    date                TEXT NOT NULL,
    company             TEXT,
    status              TEXT,
    amount              NUMERIC,
    source_file         TEXT,
    first_run_id        INTEGER NOT NULL REFERENCES load_runs (run_id),
    last_changed_run_id INTEGER NOT NULL REFERENCES load_runs (run_id)
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (and create if needed) the SQLite database.

    Args:
        db_path: File path, or ":memory:" for a throwaway database.

    Returns:
        An open connection with the schema applied.
    """
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.executescript(SCHEMA)
    return conn


def _to_db_value(value: object) -> object:
    """Turn blanks and pandas missing values (None / NaN / NA) into None."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _normalize_row(row: pd.Series) -> dict[str, object]:
    columns = [KEY_COLUMN, *CONTENT_COLUMNS, "_source_file"]
    values = {column: _to_db_value(row.get(column)) for column in columns}

    email = values[KEY_COLUMN]
    if isinstance(email, str):
        values[KEY_COLUMN] = email.lower()

    amount = values["amount"]
    values["amount"] = float(amount) if amount is not None else None

    missing = [column for column in REQUIRED_COLUMNS if values[column] is None]
    if missing:
        raise ValueError(
            f"Row {values[KEY_COLUMN]!r} is missing required fields: {', '.join(missing)}. "
            "Rows should pass the cleaning pipeline before loading."
        )
    return values


def upsert_customers(conn: sqlite3.Connection, dataframe: pd.DataFrame) -> dict[str, int]:
    """Load cleaned rows with insert / update / skip-if-unchanged semantics.

    The email is the natural key. A row that already exists with identical
    content is left untouched, so re-running the same batch changes nothing.
    The whole load is one transaction: if any row fails, nothing is written.

    Args:
        conn: Connection returned by ``connect``.
        dataframe: Output of the cleaning pipeline (``result['output']``).

    Returns:
        Counts for this run: ``run_id``, ``rows_in``, ``inserted``, ``updated``,
        ``unchanged``.

    Raises:
        ValueError: If required columns are missing or a row has no value for them.
    """
    missing_columns = [column for column in REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

    inserted = updated = unchanged = 0
    loaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    with conn:
        run_id = conn.execute(
            "INSERT INTO load_runs (loaded_at, rows_in, inserted, updated, unchanged) "
            "VALUES (?, ?, 0, 0, 0)",
            (loaded_at, len(dataframe)),
        ).lastrowid

        for _, row in dataframe.iterrows():
            values = _normalize_row(row)
            existing = conn.execute(
                "SELECT name, phone, date, company, status, amount FROM customers WHERE email = ?",
                (values[KEY_COLUMN],),
            ).fetchone()
            new_content = tuple(values[column] for column in CONTENT_COLUMNS)

            if existing is None:
                conn.execute(
                    "INSERT INTO customers (email, name, phone, date, company, status, amount, "
                    "source_file, first_run_id, last_changed_run_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (values[KEY_COLUMN], *new_content, values["_source_file"], run_id, run_id),
                )
                inserted += 1
            elif tuple(existing) == new_content:
                unchanged += 1
            else:
                conn.execute(
                    "UPDATE customers SET name = ?, phone = ?, date = ?, company = ?, status = ?, "
                    "amount = ?, source_file = ?, last_changed_run_id = ? WHERE email = ?",
                    (*new_content, values["_source_file"], run_id, values[KEY_COLUMN]),
                )
                updated += 1

        conn.execute(
            "UPDATE load_runs SET inserted = ?, updated = ?, unchanged = ? WHERE run_id = ?",
            (inserted, updated, unchanged, run_id),
        )

    return {
        "run_id": int(run_id),
        "rows_in": int(len(dataframe)),
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
    }


def load_checks(path: Path = CHECKS_FILE) -> dict[str, str]:
    """Read named SQL checks from a file.

    Each check starts with a ``-- name: <check_name>`` line and ends at the next
    one. A check returns the violating rows, so zero rows means it passed.
    """
    checks: dict[str, str] = {}
    name: str | None = None
    lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- name:"):
            if name is not None:
                checks[name] = "\n".join(lines).strip()
            name = line.split(":", 1)[1].strip()
            lines = []
        elif name is not None:
            lines.append(line)
    if name is not None:
        checks[name] = "\n".join(lines).strip()
    return checks


def run_validation_checks(conn: sqlite3.Connection) -> dict[str, list[tuple]]:
    """Run every SQL check and return the violating rows per check name."""
    return {name: conn.execute(sql).fetchall() for name, sql in load_checks().items()}


def failed_checks(results: dict[str, list[tuple]]) -> dict[str, list[tuple]]:
    """Keep only checks that failed.

    Checks named ``review_*`` are items for a human to look at (for example
    statistical outliers). They are reported but never count as failures.
    """
    return {
        name: rows
        for name, rows in results.items()
        if rows and not name.startswith("review_")
    }


def reconcile_summary(summary: dict) -> bool:
    """Check that rows read = rows kept + duplicates removed + invalid rows."""
    accounted = (
        summary["rows_after_cleaning"] + summary["duplicates_removed"] + summary["invalid_rows"]
    )
    return summary["rows_read"] == accounted
