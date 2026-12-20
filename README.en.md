[繁體中文](README.md) | English

# Python File Automation Demo

Clean, dedupe and merge messy CSV/Excel files into a usable report, and re-running the same data never creates duplicates.

A compact portfolio demo that shows how I build Python workflows for cleaning, standardizing, merging, and exporting business data with a simple UI.

**Live Demo:** [Demo URL](https://python-file-web-automation-demo.whotiger.com/)

> This repository is published for portfolio review and client evaluation.
> It is a demo, not a full production package.
> Production deployment, hardening, and client-specific implementation are provided as paid work.

![Demo Preview](samples/file-automation-cover.png)

## What This Demo Shows

- CSV / Excel cleanup workflow
- Column standardization and normalization
- Duplicate removal
- Summary and export generation
- Public webpage data intake into the same workflow
- A simple UI for non-technical users

## SQL Layer: Safe Re-runs and Validation Queries

The cleaning pipeline removes duplicates inside one run. The SQL layer covers what happens when the **same data arrives again**: cleaned rows are loaded into SQLite, keyed by email, so a re-run changes nothing.

```bash
python -m src.db_demo --reset      # loads the sample files twice, then runs the SQL checks
python src/main.py --db output/customers.db   # real run: also upserts into a SQLite file
```

Example output of the demo:

```text
Load #1: read 6, kept 3, duplicates removed 1, invalid 2 (balanced: True) -> inserted 3, updated 0, unchanged 0; rows in table: 3
Load #2: read 6, kept 3, duplicates removed 1, invalid 2 (balanced: True) -> inserted 0, updated 0, unchanged 3; rows in table: 3
```

**How a re-run is made safe** (`src/database.py`)

- Email is the table's primary key. Each row is looked up first: new → insert, same content → skip, changed → update. A row that has not changed is not touched at all.
- The whole load is one transaction: if one row is bad, nothing is written.
- Every load is recorded in a `load_runs` table (rows in, inserted, updated, unchanged), so a re-run is visible as "0 inserted, 3 unchanged".

**How cleaning results are validated** (`sql/validation_checks.sql`)

| Check | What it looks for | SQL used |
|---|---|---|
| Row count reconciliation | rows read = kept + duplicates removed + invalid | Python, on the run summary |
| `duplicate_email_ignoring_case` | same email in different letter case | `GROUP BY` + `HAVING` |
| `missing_required_fields` | empty required values | `WHERE` + `trim` |
| `phone_not_digits_only` | phone numbers that kept punctuation | `GLOB` |
| `invalid_date` | bad format or impossible dates such as 2026-02-30 | `GLOB`, `date()` round trip |
| `load_ledger_mismatch` | a run's "inserted" count vs. rows it actually created | `LEFT JOIN` + `GROUP BY` |
| `review_amount_outliers` | amounts above 3x the average of the other rows (review item, not a failure) | correlated subquery |

Each check returns the violating rows, so zero rows means it passed. The tests (`tests/test_database.py`) plant known bad rows and assert that each check catches them, so a check that silently returns nothing would fail the tests.

Two things the tests turned up while I wrote them: SQLite's `date()` quietly turns 2026-02-30 into 2026-03-02 instead of rejecting it (so the check compares the round trip), and an "above 3x the average" rule can never fire on a small table if the average includes the row itself (so it compares against the other rows).

This SQL layer is used from the command line and in the tests only; the online web demo is not connected to a database.

## Typical Client Use Cases

- Cleaning messy spreadsheet exports
- Combining files from different teams or systems
- Standardizing customer or business records
- Turning repetitive data cleanup into a reusable workflow
- Building a small internal automation tool for operations teams

## Commercial Work

If you need a production-ready automation tool, custom rules, deployment support, or integration into your internal workflow, I provide that separately as paid client work.
