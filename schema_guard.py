'''Validate JSONL model responses against a small JSON schema subset.'''
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path


def _matches_type(value, expected):
    if expected == 'object':
        return isinstance(value, dict)
    if expected == 'array':
        return isinstance(value, list)
    if expected == 'string':
        return isinstance(value, str)
    if expected == 'number':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == 'integer':
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == 'boolean':
        return isinstance(value, bool)
    if expected == 'null':
        return value is None
    return False


def validate_value(value, schema, path='$'):
    errors = []
    if not isinstance(schema, dict):
        return [f'{path}: schema must be an object']

    expected = schema.get('type')
    if expected is not None:
        expected_types = expected if isinstance(expected, list) else [expected]
        if not any(_matches_type(value, item) for item in expected_types):
            names = ' or '.join(str(item) for item in expected_types)
            errors.append(f'{path}: expected {names}, got {type(value).__name__}')
            return errors

    if 'enum' in schema and value not in schema['enum']:
        errors.append(f'{path}: value is not in enum')

    if isinstance(value, dict):
        required = schema.get('required', [])
        if isinstance(required, list):
            for key in required:
                if key not in value:
                    errors.append(f'{path}: missing required property {key!r}')
        properties = schema.get('properties', {})
        if isinstance(properties, dict):
            for key, child_schema in properties.items():
                if key in value:
                    errors.extend(validate_value(value[key], child_schema, f'{path}.{key}'))
            if schema.get('additionalProperties') is False:
                for key in value:
                    if key not in properties:
                        errors.append(f'{path}: unexpected property {key!r}')

    if isinstance(value, list):
        item_schema = schema.get('items')
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                errors.extend(validate_value(item, item_schema, f'{path}[{index}]'))

    if isinstance(value, str):
        minimum_length = schema.get('minLength')
        maximum_length = schema.get('maxLength')
        if isinstance(minimum_length, int) and len(value) < minimum_length:
            errors.append(f'{path}: string is shorter than {minimum_length}')
        if isinstance(maximum_length, int) and len(value) > maximum_length:
            errors.append(f'{path}: string is longer than {maximum_length}')

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get('minimum')
        maximum = schema.get('maximum')
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(f'{path}: number is less than {minimum}')
        if isinstance(maximum, (int, float)) and value > maximum:
            errors.append(f'{path}: number is greater than {maximum}')

    return errors


class QuarantineStore:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self._connection = sqlite3.connect(self.db_path)
        self._connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS quarantine (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_line INTEGER NOT NULL,
                errors TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )
        self._connection.commit()

    def add(self, source_line, errors, payload):
        self._connection.execute(
            'INSERT INTO quarantine (source_line, errors, payload) VALUES (?, ?, ?)',
            (source_line, json.dumps(errors, ensure_ascii=False), payload),
        )
        self._connection.commit()

    def count(self):
        row = self._connection.execute('SELECT COUNT(*) FROM quarantine').fetchone()
        return int(row[0])

    def close(self):
        self._connection.close()


def load_schema(path):
    with Path(path).open('r', encoding='utf-8') as handle:
        schema = json.load(handle)
    if not isinstance(schema, dict):
        raise ValueError('schema root must be an object')
    return schema


def iter_responses(path):
    with Path(path).open('r', encoding='utf-8') as handle:
        for line_number, raw in enumerate(handle, start=1):
            line = raw.rstrip('\n')
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                yield line_number, line, None, f'invalid json: {exc.msg}'
            else:
                yield line_number, line, payload, None


def run_guard(responses_path, schema_path, db_path):
    schema = load_schema(schema_path)
    store = QuarantineStore(db_path)
    valid = 0
    invalid = 0
    try:
        for line_number, raw, payload, parse_error in iter_responses(responses_path):
            if parse_error is not None:
                store.add(line_number, [parse_error], raw)
                invalid += 1
                continue
            errors = validate_value(payload, schema)
            if errors:
                store.add(line_number, errors, raw)
                invalid += 1
            else:
                valid += 1
    finally:
        store.close()
    return valid, invalid


def build_parser():
    parser = argparse.ArgumentParser(
        prog='schema-guard',
        description='Validate JSONL model responses and quarantine invalid rows.',
    )
    parser.add_argument('responses', type=Path, help='JSONL file with model responses')
    parser.add_argument('--schema', required=True, type=Path, help='JSON schema file')
    parser.add_argument(
        '--db',
        type=Path,
        default=Path('quarantine.sqlite3'),
        help='SQLite database for quarantined rows',
    )
    parser.add_argument('--quiet', action='store_true', help='suppress summary output')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        valid, invalid = run_guard(args.responses, args.schema, args.db)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f'schema-guard: {exc}', file=sys.stderr)
        return 2
    if not args.quiet:
        print(f'valid={valid} quarantined={invalid} db={args.db}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
