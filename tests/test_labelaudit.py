import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import labelaudit


class LabelAuditTest(unittest.TestCase):
    def write_rows(self, directory, rows):
        path = Path(directory) / 'train.jsonl'
        path.write_text(
            chr(10).join(json.dumps(row) for row in rows) + chr(10),
            encoding='utf-8',
        )
        return path

    def test_read_records_skips_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'train.jsonl'
            path.write_text(
                chr(10)
                + json.dumps({'text': 'alpha', 'label': 'billing'})
                + chr(10)
                + chr(10)
                + json.dumps({'text': 'beta', 'label': 'shipping'})
                + chr(10),
                encoding='utf-8',
            )
            records = labelaudit.read_records(path)
        self.assertEqual(
            [(text, label) for _, text, label in records],
            [('alpha', 'billing'), ('beta', 'shipping')],
        )

    def test_read_records_rejects_blank_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_rows(tmp, [{'text': 'alpha', 'label': '  '}])
            with self.assertRaises(labelaudit.AuditError):
                labelaudit.read_records(path)

    def test_read_records_rejects_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'train.jsonl'
            path.write_text('{bad' + chr(10), encoding='utf-8')
            with self.assertRaises(labelaudit.AuditError):
                labelaudit.read_records(path)

    def test_audit_finds_rare_labels_and_conflicts(self):
        records = [
            (1, 'shared', 'alpha'),
            (2, 'shared', 'beta'),
            (3, 'solo', 'alpha'),
            (4, 'solo', 'alpha'),
        ]
        report = labelaudit.audit(records, min_count=2, max_examples=3)
        self.assertEqual(report['records'], 4)
        self.assertEqual(report['rare'], [{'label': 'beta', 'count': 1}])
        self.assertEqual(report['conflict_count'], 1)
        self.assertEqual(report['conflicts'][0]['labels'], ['alpha', 'beta'])
        self.assertEqual(
            report['exact_duplicates'],
            [{'text': 'solo', 'label': 'alpha', 'count': 2}],
        )

    def test_main_returns_zero_for_clean_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_rows(
                tmp,
                [
                    {'text': 'alpha', 'label': 'billing'},
                    {'text': 'beta', 'label': 'billing'},
                ],
            )
            out = io.StringIO()
            with redirect_stdout(out):
                code = labelaudit.main([str(path), '--min-count', '2'])
        self.assertEqual(code, 0)
        self.assertIn('rare labels (<2): 0', out.getvalue())

    def test_main_returns_one_and_json_for_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_rows(
                tmp,
                [
                    {'text': 'shared', 'label': 'billing'},
                    {'text': 'shared', 'label': 'shipping'},
                ],
            )
            out = io.StringIO()
            with redirect_stdout(out):
                code = labelaudit.main(
                    [str(path), '--min-count', '1', '--json']
                )
        self.assertEqual(code, 1)
        report = json.loads(out.getvalue())
        self.assertEqual(report['conflict_count'], 1)

    def test_main_returns_two_on_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'missing.jsonl'
            err = io.StringIO()
            with redirect_stderr(err):
                code = labelaudit.main([str(path)])
        self.assertEqual(code, 2)
        self.assertIn('labelaudit:', err.getvalue())
