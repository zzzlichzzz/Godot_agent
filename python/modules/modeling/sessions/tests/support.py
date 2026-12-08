"""Minimal fake document-core port for session-state unit tests.

Integration tests exercise the real ModelingCore. Keeping these pure state
tests on a local port prevents the sessions owner from importing its provider.
"""
from copy import deepcopy
import json

from python.kernel.errors import AppError


class FakeDocumentCore:
    def model_error(self, message, kind='invalid_input'):
        raise AppError(kind, message)

    def validate_identifier(self, value):
        if (not isinstance(value, str) or not value or len(value) > 128
                or any(ord(char) < 32 for char in value)):
            self.model_error('Identifier is invalid.')
        return value

    def validate_integer(self, value):
        if type(value) is not int or value < 0 or value > 9007199254740991:
            self.model_error('Expected a bounded non-negative integer.')
        return value

    def require_keys(self, value, required, optional=()):
        if not isinstance(value, dict) or set(value) != set(required) | set(optional):
            self.model_error('Object fields are invalid.', 'conflict')

    def new(self, model_id, name='Model'):
        return dict(schema_version=1, model_id=model_id, name=name, revision=0, elements=[])

    def validate(self, document):
        required = {'schema_version', 'model_id', 'name', 'revision', 'elements'}
        if not isinstance(document, dict) or set(document) != required:
            self.model_error('Document fields are invalid.', 'conflict')
        if document['schema_version'] != 1 or not isinstance(document['name'], str):
            self.model_error('Document values are invalid.', 'conflict')
        self.validate_identifier(document['model_id'])
        self.validate_integer(document['revision'])
        if not isinstance(document['elements'], list):
            self.model_error('Document elements are invalid.', 'conflict')
        seen = set()
        for element in document['elements']:
            if (not isinstance(element, dict) or set(element) != {'id', 'type'}
                    or not isinstance(element['type'], str)):
                self.model_error('Document element is invalid.', 'conflict')
            self.validate_identifier(element['id'])
            if element['id'] in seen:
                self.model_error('Document element is duplicated.', 'conflict')
            seen.add(element['id'])
        return deepcopy(document)

    def serialize_owned(self, document):
        try:
            raw = (json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                   + '\n').encode('utf-8')
        except (TypeError, ValueError, UnicodeError, RecursionError):
            self.model_error('Document cannot be serialized.')
        if len(raw) > 8 * 1024 * 1024:
            self.model_error('Document exceeds the model budget.')
        return raw

    def serialize(self, document):
        return self.serialize_owned(self.validate(document))

    def transition(self, document, operations, request_id):
        candidate = self.validate(document)
        affected = []
        for operation in operations:
            if not isinstance(operation, dict):
                self.model_error('Operation is invalid.')
            if operation.get('op') == 'add':
                item = {'id': self.validate_identifier(operation.get('id')),
                        'type': operation.get('type')}
                if any(row['id'] == item['id'] for row in candidate['elements']):
                    self.model_error('Element already exists.')
                candidate['elements'].append(item)
                affected.append(item['id'])
            elif operation.get('op') == 'rename' and isinstance(operation.get('name'), str):
                candidate['name'] = operation['name']
            elif operation.get('op') == 'delete' and isinstance(operation.get('ids'), list):
                remove = set(operation['ids'])
                if not remove or not remove.issubset({row['id'] for row in candidate['elements']}):
                    self.model_error('Cannot delete a missing element.')
                candidate['elements'] = [row for row in candidate['elements'] if row['id'] not in remove]
                affected.extend(sorted(remove))
            else:
                self.model_error('Operation is unsupported by the fake document core.')
        candidate['revision'] = self.validate_integer(candidate['revision'] + 1)
        candidate = self.validate(candidate)
        receipt = dict(revision=candidate['revision'], request_id=request_id,
                       affected_ids=sorted(set(affected)),
                       stats=dict(revision=candidate['revision'], elements=len(candidate['elements'])))
        return candidate, receipt
