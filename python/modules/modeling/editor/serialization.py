"""Bounded JSON boundary, kept outside the geometry domain (R-11)."""
import json
from .domain.document import MAX_BYTES, fail, validate


def canonical(doc):
    result = (json.dumps(validate(doc), ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                         allow_nan=False)+'\n').encode('utf-8')
    if len(result) > MAX_BYTES:
        fail('Serialized model exceeds 8 MiB.')
    return result


def parse(raw):
    if not isinstance(raw, (bytes, str)) or len(raw) > MAX_BYTES:
        fail('Model source must be UTF-8 JSON, at most 8 MiB.')
    def pairs(items):
        row = {}
        for key, value in items:
            if key in row:
                fail('Duplicate JSON key.')
            row[key] = value
        return row
    def constant(_):
        fail('Non-finite JSON number.')
    try:
        if isinstance(raw, bytes):
            raw = raw.decode('utf-8')
        if len(raw.encode('utf-8')) > MAX_BYTES:
            fail('Model source exceeds 8 MiB.')
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
        return validate(result)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        fail('Invalid or excessively nested model JSON; original source was not changed.')
