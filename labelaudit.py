#!/usr/bin/env python3
'''Audit JSONL classification labels for rare classes and duplicate conflicts.'''

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

DEFAULT_MIN_COUNT = 20
DEFAULT_MAX_EXAMPLES = 5


class AuditError(Exception):
    '''Raised when the input cannot be audited.'''


def iter_jsonl(path: Path):
    '''Yield (line_number, object) pairs from a JSONL file.'''
    with path.open('r', encoding='utf-8') as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise AuditError(
                    f'{path}:{line_number}: invalid JSON: {exc.msg}'
                ) from exc
            if not isinstance(row, dict):
                raise AuditError(f'{path}:{line_number}: expected a JSON object')
            yield line_number, row


def read_records(path: Path, text_field: str = 'text', label_field: str = 'label'):
    '''Read and validate records, returning (line_number, text, label) tuples.'''
    records = []
    for line_number, row in iter_jsonl(path):
        text = row.get(text_field)
        label = row.get(label_field)
        if not isinstance(text, str) or not text.strip():
            raise AuditError(
                f'{path}:{line_number}: missing or blank {text_field!r}'
            )
        if not isinstance(label, str) or not label.strip():
            raise AuditError(
                f'{path}:{line_number}: missing or blank {label_field!r}'
            )
        records.append((line_number, text.strip(), label.strip()))
    if not records:
        raise AuditError(f'{path}: no non-empty records found')
    return records


def _connect(records):
    connection = sqlite3.connect(':memory:')
    connection.execute(
        'CREATE TABLE records (line_number INTEGER, text TEXT, label TEXT)'
    )
    connection.executemany(
        'INSERT INTO records (line_number, text, label) VALUES (?, ?, ?)',
        records,
    )
    return connection


def _conflicts(connection, limit: int):
    rows = connection.execute(
        '''
        SELECT text, COUNT(DISTINCT label) AS label_count
        FROM records
        GROUP BY text
        HAVING COUNT(DISTINCT label) > 1
        ORDER BY text
        '''
    ).fetchall()
    conflicts = []
    for text, label_count in rows:
        labels = [
            row[0]
            for row in connection.execute(
                'SELECT DISTINCT label FROM records WHERE text = ? ORDER BY label',
                (text,),
            )
        ]
        conflicts.append(
            {'text': text, 'label_count': label_count, 'labels': labels}
        )
    return conflicts[:limit], len(conflicts)


def audit(records, min_count: int = DEFAULT_MIN_COUNT,
          max_examples: int = DEFAULT_MAX_EXAMPLES):
    '''Return a report for validated records.'''
    if min_count < 1:
        raise AuditError('--min-count must be at least 1')
    if max_examples < 1:
        raise AuditError('--max-examples must be at least 1')
    connection = _connect(records)
    try:
        labels = [
            {'label': label, 'count': count}
            for label, count in connection.execute(
                '''
                SELECT label, COUNT(*)
                FROM records
                GROUP BY label
                ORDER BY COUNT(*) ASC, label ASC
                '''
            )
        ]
        rare = [item for item in labels if item['count'] < min_count]
        conflict_examples, conflict_count = _conflicts(connection, max_examples)
        exact_rows = connection.execute(
            '''
            SELECT text, label, COUNT(*)
            FROM records
            GROUP BY text, label
            HAVING COUNT(*) > 1
            ORDER BY COUNT(*) DESC, text ASC
            LIMIT ?
            ''',
            (max_examples,),
        ).fetchall()
    finally:
        connection.close()
    return {
        'records': len(records),
        'labels': labels,
        'rare': rare,
        'conflicts': conflict_examples,
        'conflict_count': conflict_count,
        'exact_duplicates': [
            {'text': text, 'label': label, 'count': count}
            for text, label, count in exact_rows
        ],
    }


def format_human(report, min_count: int):
    '''Format a report for terminal output.'''
    lines = [
        'records: {}'.format(report['records']),
        'labels: {}'.format(len(report['labels'])),
        'rare labels (<{}): {}'.format(min_count, len(report['rare'])),
    ]
    for item in report['rare']:
        lines.append('  {} {}'.format(item['label'], item['count']))
    lines.append('conflicting duplicates: {}'.format(report['conflict_count']))
    for item in report['conflicts']:
        lines.append('  {!r} -> {}'.format(item['text'], ', '.join(item['labels'])))
    if report['exact_duplicates']:
        lines.append('exact duplicate rows:')
        for item in report['exact_duplicates']:
            lines.append(
                '  {!r} {} x{}'.format(item['text'], item['label'], item['count'])
            )
    return chr(10).join(lines)


def build_parser():
    '''Build the command-line parser.'''
    parser = argparse.ArgumentParser(
        prog='labelaudit',
        description='Audit JSONL classification labels for rare classes and conflicts.',
    )
    parser.add_argument('input', type=Path, help='JSONL file with text and label fields')
    parser.add_argument(
        '--min-count',
        type=int,
        default=DEFAULT_MIN_COUNT,
        help='flag labels below this count (default: 20)',
    )
    parser.add_argument('--text-field', default='text', help='text field name')
    parser.add_argument('--label-field', default='label', help='label field name')
    parser.add_argument('--json', action='store_true', dest='as_json',
                        help='emit a JSON report')
    parser.add_argument(
        '--max-examples',
        type=int,
        default=DEFAULT_MAX_EXAMPLES,
        help='limit conflict and duplicate examples (default: 5)',
    )
    return parser


def main(argv=None):
    '''Run the CLI and return an exit code.'''
    args = build_parser().parse_args(argv)
    try:
        records = read_records(args.input, args.text_field, args.label_field)
        report = audit(records, args.min_count, args.max_examples)
    except (AuditError, OSError) as exc:
        print(f'labelaudit: {exc}', file=sys.stderr)
        return 2
    if args.as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(format_human(report, args.min_count))
    return 1 if report['rare'] or report['conflict_count'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
