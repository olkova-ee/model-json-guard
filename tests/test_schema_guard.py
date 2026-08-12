import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from schema_guard import QuarantineStore, main, run_guard, validate_value


SCHEMA = {
    'type': 'object',
    'required': ['name', 'score'],
    'properties': {
        'name': {'type': 'string', 'minLength': 1},
        'score': {'type': 'integer', 'minimum': 0, 'maximum': 100},
        'tags': {'type': 'array', 'items': {'type': 'string'}},
    },
    'additionalProperties': False,
}


class ValidateValueTests(unittest.TestCase):
    def test_valid_object(self):
        value = {'name': 'Ada', 'score': 91, 'tags': ['math', 'code']}
        self.assertEqual(validate_value(value, SCHEMA), [])

    def test_required_property(self):
        errors = validate_value({'name': 'Ada'}, SCHEMA)
        self.assertTrue(any('missing required property' in error for error in errors))

    def test_wrong_type_stops_nested_checks(self):
        errors = validate_value({'name': 'Ada', 'score': 'high'}, SCHEMA)
        self.assertEqual(len(errors), 1)
        self.assertIn('expected integer', errors[0])

    def test_additional_property(self):
        errors = validate_value({'name': 'Ada', 'score': 91, 'extra': True}, SCHEMA)
        self.assertTrue(any('unexpected property' in error for error in errors))

    def test_array_items(self):
        errors = validate_value({'name': 'Ada', 'score': 91, 'tags': ['ok', 3]}, SCHEMA)
        self.assertTrue(any('tags[1]' in error for error in errors))

    def test_enum_and_bounds(self):
        schema = {'type': 'string', 'enum': ['low', 'high'], 'minLength': 3}
        self.assertEqual(validate_value('low', schema), [])
        self.assertTrue(validate_value('mid', schema))
        self.assertTrue(validate_value('x', schema))


class QuarantineStoreTests(unittest.TestCase):
    def test_add_and_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / 'quarantine.sqlite3'
            payload = json.dumps({'name': 'Ada'})
            store = QuarantineStore(db_path)
            store.add(4, ['missing field'], payload)
            self.assertEqual(store.count(), 1)
            store.close()

            connection = sqlite3.connect(db_path)
            row = connection.execute(
                'SELECT source_line, errors, payload FROM quarantine'
            ).fetchone()
            connection.close()
            self.assertEqual(row[0], 4)
            self.assertIn('missing field', row[1])
            self.assertEqual(row[2], payload)


class RunGuardTests(unittest.TestCase):
    def test_run_quarantines_invalid_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            responses = root / 'responses.jsonl'
            schema = root / 'schema.json'
            db_path = root / 'quarantine.sqlite3'
            lines = [
                json.dumps({'name': 'Ada', 'score': 91}),
                json.dumps({'name': 'Grace', 'score': 'high'}),
                'not json',
            ]
            responses.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            schema.write_text(json.dumps(SCHEMA), encoding='utf-8')

            valid, invalid = run_guard(responses, schema, db_path)

            self.assertEqual((valid, invalid), (1, 2))
            connection = sqlite3.connect(db_path)
            rows = connection.execute(
                'SELECT source_line FROM quarantine ORDER BY source_line'
            ).fetchall()
            connection.close()
            self.assertEqual([row[0] for row in rows], [2, 3])

    def test_main_returns_zero_after_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            responses = root / 'responses.jsonl'
            schema = root / 'schema.json'
            db_path = root / 'quarantine.sqlite3'
            responses.write_text(json.dumps({'name': 'Ada'}) + '\n', encoding='utf-8')
            schema.write_text(json.dumps(SCHEMA), encoding='utf-8')
            code = main([
                str(responses),
                '--schema', str(schema),
                '--db', str(db_path),
                '--quiet',
            ])
            self.assertEqual(code, 0)
            self.assertTrue(db_path.exists())


if __name__ == '__main__':
    unittest.main()
