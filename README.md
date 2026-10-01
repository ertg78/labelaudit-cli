# labelaudit-cli

Classification labels drift. A class with 400 rows in January can sit at six rows in March, and a relabeling pass can leave the same text under two labels. This tool reads JSONL, stores rows in an in-memory SQLite table, and reports both problems before training.

## What it checks

- Counts every label across non-empty JSONL lines.
- Flags labels below `--min-count` (default 20).
- Groups records by `text`; a group with more than one label is a conflict.
- Lists exact duplicate `(text, label)` pairs separately.
- Stops on malformed JSON, non-object rows, and missing or blank `text`/`label`.
- Ignores blank lines between records.

## Usage

```sh
python labelaudit.py train.jsonl --min-count 20
```

Sample output:

```text
records: 8
labels: 3
rare labels (<20): 2
  billing 1
  shipping 2
conflicting duplicates: 1
  'where is my parcel' -> billing, shipping
exact duplicate rows:
  'refund status' billing x2
```

Add `--json` for a machine-readable report. The process exits 1 when rare labels or conflicts are present, 0 when clean, and 2 on input errors.

## Caveats

- Duplicate text matching is exact after trimming outer whitespace; casing and punctuation are preserved.
- The database is in memory, so large files need enough RAM for the row count.
- `--max-examples` limits how many conflict and duplicate examples print, not how many are counted.

## Tests

```sh
python -m unittest discover -s tests -v
```
