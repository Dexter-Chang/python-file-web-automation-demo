from pathlib import Path
import sys

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import SAMPLES_DIR  # noqa: E402
from src.database import (  # noqa: E402
    connect,
    failed_checks,
    reconcile_summary,
    run_validation_checks,
    upsert_customers,
)
from src.pipeline import process_dataframes  # noqa: E402
from src.reader import read_single_file  # noqa: E402


def make_batch() -> pd.DataFrame:
    return pd.DataFrame(
        {
            'name': ['Alice Chen', 'Bob Lin', 'Carol Wu'],
            'email': ['alice@example.com', 'bob@example.com', 'carol@example.com'],
            'phone': ['0912345678', '0922111333', '0933444555'],
            'date': ['2026-03-19', '2026-03-20', '2026-03-21'],
            'company': ['Acme', None, 'Globex'],
            'status': ['active', 'active', 'lead'],
            'amount': ['1000.00', '2500.50', '300.00'],
            '_source_file': ['a.csv', 'a.csv', 'a.csv'],
        }
    )


def count_customers(conn) -> int:
    return conn.execute('SELECT COUNT(*) FROM customers').fetchone()[0]


def snapshot(conn) -> list[tuple]:
    return conn.execute('SELECT * FROM customers ORDER BY email').fetchall()


def test_first_load_inserts_every_row() -> None:
    conn = connect(':memory:')

    stats = upsert_customers(conn, make_batch())

    assert (stats['inserted'], stats['updated'], stats['unchanged']) == (3, 0, 0)
    assert count_customers(conn) == 3


def test_loading_same_batch_twice_changes_nothing() -> None:
    conn = connect(':memory:')
    upsert_customers(conn, make_batch())
    before = snapshot(conn)

    second = upsert_customers(conn, make_batch())

    assert (second['inserted'], second['updated'], second['unchanged']) == (0, 0, 3)
    assert snapshot(conn) == before
    assert conn.execute('SELECT COUNT(*) FROM load_runs').fetchone()[0] == 2


def test_changed_row_is_updated_and_others_untouched() -> None:
    conn = connect(':memory:')
    upsert_customers(conn, make_batch())
    changed = make_batch()
    changed.loc[changed['email'] == 'bob@example.com', 'amount'] = '9999.00'

    stats = upsert_customers(conn, changed)

    assert (stats['inserted'], stats['updated'], stats['unchanged']) == (0, 1, 2)
    amount = conn.execute("SELECT amount FROM customers WHERE email = 'bob@example.com'").fetchone()[0]
    assert amount == 9999.0
    untouched = conn.execute(
        "SELECT last_changed_run_id FROM customers WHERE email = 'alice@example.com'"
    ).fetchone()[0]
    assert untouched == 1


def test_new_rows_in_later_batch_are_added() -> None:
    conn = connect(':memory:')
    upsert_customers(conn, make_batch())
    later = pd.concat(
        [
            make_batch().iloc[:1],
            pd.DataFrame(
                {
                    'name': ['Dan Ho'],
                    'email': ['DAN@example.com'],
                    'phone': ['0955666777'],
                    'date': ['2026-03-22'],
                    'company': [None],
                    'status': ['lead'],
                    'amount': [None],
                    '_source_file': ['b.csv'],
                }
            ),
        ],
        ignore_index=True,
    )

    stats = upsert_customers(conn, later)

    assert (stats['inserted'], stats['updated'], stats['unchanged']) == (1, 0, 1)
    assert count_customers(conn) == 4
    assert conn.execute("SELECT 1 FROM customers WHERE email = 'dan@example.com'").fetchone() is not None


def test_missing_values_are_stored_as_null_not_text() -> None:
    conn = connect(':memory:')
    batch = make_batch()
    batch['company'] = batch['company'].astype('string')

    upsert_customers(conn, batch)

    company = conn.execute("SELECT company FROM customers WHERE email = 'bob@example.com'").fetchone()[0]
    assert company is None


def test_failed_load_writes_nothing() -> None:
    conn = connect(':memory:')
    batch = make_batch()
    batch.loc[2, 'phone'] = None

    with pytest.raises(ValueError):
        upsert_customers(conn, batch)

    assert count_customers(conn) == 0
    assert conn.execute('SELECT COUNT(*) FROM load_runs').fetchone()[0] == 0


def test_validation_checks_pass_on_clean_data() -> None:
    conn = connect(':memory:')
    upsert_customers(conn, make_batch())
    upsert_customers(conn, make_batch())

    assert failed_checks(run_validation_checks(conn)) == {}


def test_validation_checks_catch_planted_bad_rows() -> None:
    conn = connect(':memory:')
    upsert_customers(conn, make_batch())
    conn.executescript(
        """
        INSERT INTO customers (email, name, phone, date, amount, first_run_id, last_changed_run_id)
        VALUES ('ALICE@example.com', 'Alice Dup', '0911000000', '2026-03-19', 10, 1, 1);
        INSERT INTO customers (email, name, phone, date, amount, first_run_id, last_changed_run_id)
        VALUES ('bad.phone@example.com', 'Bad Phone', '0912-345-678', '2026-03-19', 10, 1, 1);
        INSERT INTO customers (email, name, phone, date, amount, first_run_id, last_changed_run_id)
        VALUES ('bad.date@example.com', 'Bad Date', '0911000001', '2026-02-30', 10, 1, 1);
        INSERT INTO customers (email, name, phone, date, amount, first_run_id, last_changed_run_id)
        VALUES ('blank@example.com', '  ', '0911000003', '2026-03-19', 10, 1, 1);
        """
    )

    flagged = failed_checks(run_validation_checks(conn))

    assert set(flagged) == {
        'duplicate_email_ignoring_case',
        'phone_not_digits_only',
        'invalid_date',
        'missing_required_fields',
        'load_ledger_mismatch',
    }
    assert [row[0] for row in flagged['invalid_date']] == ['bad.date@example.com']


def test_amount_outliers_are_reported_but_not_failures() -> None:
    conn = connect(':memory:')
    batch = make_batch()
    batch.loc[batch['email'] == 'bob@example.com', 'amount'] = '90000.00'
    upsert_customers(conn, batch)

    results = run_validation_checks(conn)

    assert [row[0] for row in results['review_amount_outliers']] == ['bob@example.com']
    assert failed_checks(results) == {}


def test_samples_loaded_twice_through_the_real_pipeline() -> None:
    frames = [
        read_single_file(SAMPLES_DIR / 'sample_before_1.csv'),
        read_single_file(SAMPLES_DIR / 'sample_before_2.xlsx'),
    ]
    names = ['sample_before_1.csv', 'sample_before_2.xlsx']
    conn = connect(':memory:')

    first = process_dataframes(frames, file_names=names)
    first_stats = upsert_customers(conn, first['output'])
    second = process_dataframes(frames, file_names=names)
    second_stats = upsert_customers(conn, second['output'])

    assert reconcile_summary(first['summary'])
    assert first_stats['inserted'] == len(first['output'])
    assert (second_stats['inserted'], second_stats['updated']) == (0, 0)
    assert count_customers(conn) == len(first['output'])
    assert failed_checks(run_validation_checks(conn)) == {}


def test_reconcile_summary_detects_unaccounted_rows() -> None:
    good = {'rows_read': 10, 'rows_after_cleaning': 6, 'duplicates_removed': 3, 'invalid_rows': 1}
    bad = {**good, 'rows_after_cleaning': 5}

    assert reconcile_summary(good) is True
    assert reconcile_summary(bad) is False
