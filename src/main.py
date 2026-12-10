from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .config import load_column_aliases, load_rules
    from .database import connect, upsert_customers
    from .pipeline import process_dataframes
    from .reader import load_input_data
    from .reporter import setup_logging, write_master_file, write_rejected_rows, write_summary
    from .utils import archive_file, ensure_directories
except ImportError:
    from config import load_column_aliases, load_rules
    from database import connect, upsert_customers
    from pipeline import process_dataframes
    from reader import load_input_data
    from reporter import setup_logging, write_master_file, write_rejected_rows, write_summary
    from utils import archive_file, ensure_directories


def run(db_path: Path | None = None) -> dict:
    ensure_directories()
    logger = setup_logging()
    column_aliases = load_column_aliases()
    rules = load_rules()

    dataframes, file_paths = load_input_data()
    result = process_dataframes(
        dataframes=dataframes,
        file_names=[path.name for path in file_paths],
        column_aliases=column_aliases,
        rules=rules,
    )

    if not dataframes:
        logger.info('No input files found.')
        write_summary(result['summary'])
        return result['summary']

    output_path = write_master_file(result['output'])
    write_rejected_rows(result['rejected'])
    summary = dict(result['summary'])
    summary['output_file'] = str(output_path.relative_to(output_path.parent.parent))

    if db_path is not None:
        conn = connect(db_path)
        try:
            summary['database'] = {'path': str(db_path), **upsert_customers(conn, result['output'])}
        finally:
            conn.close()
        logger.info('Loaded into database: %s', summary['database'])

    write_summary(summary)

    for file_path in file_paths:
        archived_path = archive_file(file_path)
        logger.info('Archived processed file: %s', archived_path.name)

    logger.info('Processing completed: %s', summary)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Clean files in input/ and write output/master.csv.')
    parser.add_argument(
        '--db',
        type=Path,
        default=None,
        help='Optional SQLite file. When given, cleaned rows are also upserted into it.',
    )
    result = run(db_path=parser.parse_args().db)
    print('Processing completed.')
    print(result)
