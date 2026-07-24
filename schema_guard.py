'''Validate JSONL model responses against a small JSON schema subset.'''
from __future__ import annotations

import json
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


def load_schema(path):
    with Path(path).open('r', encoding='utf-8') as handle:
        schema = json.load(handle)
    if not isinstance(schema, dict):
        raise ValueError('schema root must be an object')
    return schema
