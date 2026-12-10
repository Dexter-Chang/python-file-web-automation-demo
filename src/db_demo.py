"""Load the bundled samples into SQLite twice, then run the SQL checks.

Usage:
    python -m src.db_demo [--db output/demo_customers.db] [--reset]

The second load is the point of the demo: the same batch goes in again and the
table must not change.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from .config import OUTPUT_DIR, SAMPLES_DIR
    from .database import connect, failed_checks, reconcile_summary, run_validation_checks, upsert_customers
    from .pipeline import process_dataframes
    from .reader import read_single_file
except ImportError:
    from config import OUTPUT_DIR, SAMPLES_DIR
    from database import connect, failed_checks, reconcile_summary, run_validation_checks, upsert_customers
    from pipeline import process_dataframes
    from reader import read_single_file

SAMPLE_FILES = ['sample_before_1.csv', 'sample_before_2.xlsx']


def main(db_path: Path, reset: bool) -> int:
    if db_path.exists():
        if not reset:
            print(f'{db_path} already exists. Use --reset to recreate it, or pass another --db path.')
            return 2
        db_path.unlink()

    conn = connect(db_path)
    try:
        for attempt in (1, 2):
            frames = [read_single_file(SAMPLES_DIR / name) for name in SAMPLE_FILES]
            result = process_dataframes(frames, file_names=SAMPLE_FILES)
            summary = result['summary']
            balanced = reconcile_summary(summary)
            stats = upsert_customers(conn, result['output'])
            total = conn.execute('SELECT COUNT(*) FROM customers').fetchone()[0]
            print(
                f"Load #{attempt}: read {summary['rows_read']}, kept {summary['rows_after_cleaning']}, "
                f"duplicates removed {summary['duplicates_removed']}, invalid {summary['invalid_rows']} "
                f"(balanced: {balanced}) -> inserted {stats['inserted']}, updated {stats['updated']}, "
                f"unchanged {stats['unchanged']}; rows in table: {total}"
            )

        results = run_validation_checks(conn)
        failures = failed_checks(results)
        for name, rows in results.items():
            label = 'REVIEW' if name.startswith('review_') and rows else ('FAIL' if rows else 'ok')
            print(f'  [{label}] {name}: {len(rows)} row(s)')
        print(f'Database: {db_path}')
        return 1 if failures else 0
    finally:
        conn.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--db', type=Path, default=OUTPUT_DIR / 'demo_customers.db')
    parser.add_argument('--reset', action='store_true', help='Delete the --db file first if it exists.')
    args = parser.parse_args()
    sys.exit(main(args.db, args.reset))
