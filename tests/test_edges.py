import unittest

from schema_guard import validate_value


class EdgeCaseTests(unittest.TestCase):
    def test_type_list_accepts_either_type(self):
        schema = {'type': ['string', 'null']}
        self.assertEqual(validate_value(None, schema), [])
        self.assertEqual(validate_value('ok', schema), [])
        self.assertTrue(validate_value(3, schema))

    def test_boolean_is_not_integer(self):
        schema = {'type': 'integer'}
        errors = validate_value(True, schema)
        self.assertEqual(len(errors), 1)
        self.assertIn('expected integer', errors[0])

    def test_nested_object_required_field(self):
        schema = {
            'type': 'object',
            'properties': {
                'meta': {
                    'type': 'object',
                    'required': ['source'],
                    'properties': {'source': {'type': 'string'}},
                }
            },
        }
        errors = validate_value({'meta': {}}, schema)
        self.assertTrue(any('meta: missing required property' in error for error in errors))

    def test_empty_schema_accepts_value(self):
        self.assertEqual(validate_value({'anything': 1}, {}), [])


if __name__ == '__main__':
    unittest.main()
