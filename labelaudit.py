#!/usr/bin/env python3
'''Audit JSONL classification labels for rare classes and duplicate conflicts.'''

from __future__ import annotations

import json
import sys
from pathlib import Path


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


def main(argv=None):
    '''Read a JSONL file and print the record count.'''
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 1:
        print('usage: labelaudit train.jsonl', file=sys.stderr)
        return 2
    try:
        records = read_records(Path(argv[0]))
    except (AuditError, OSError) as exc:
        print(f'labelaudit: {exc}', file=sys.stderr)
        return 2
    print('records: {}'.format(len(records)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
