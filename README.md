# model-json-guard

Model JSON Guard is a small learning project for checking JSONL responses from a model against a JSON schema. It keeps good rows moving and puts bad rows in SQLite so you can inspect them later.

## What it does

- Reads one JSON object per line from a responses file.
- Checks required fields, basic types, nested arrays, enum values, and simple bounds.
- Treats malformed JSON lines as invalid rows instead of stopping the run.
- Writes every invalid row to a `quarantine` table with line number, errors, and raw payload.
- Prints a short summary so you can see how many rows passed.

## Schema subset

The validator is intentionally small. It supports:

- `type`: object, array, string, number, integer, boolean, null
- `required` and `properties`
- `additionalProperties: false`
- `items` for arrays
- `enum`, `minLength`, `maxLength`, `minimum`, `maximum`

## Usage

```sh
python schema_guard.py responses.jsonl --schema out.schema.json --db quarantine.sqlite3
```

Example output:

```text
valid=18 quarantined=2 db=quarantine.sqlite3
```

Inspect the quarantine table:

```sh
sqlite3 quarantine.sqlite3 'select source_line, errors from quarantine;'
```

## Tests

```sh
python -m unittest discover -s tests
```

## Caveats

- This is a teaching implementation, not a complete JSON Schema engine.
- `$ref`, `oneOf`, and format checks are not implemented.
- The database is append-only across runs, so clear it if you want a fresh review.
- Schema files must have an object at the root.
