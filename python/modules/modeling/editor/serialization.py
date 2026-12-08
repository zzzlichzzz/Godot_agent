"""Bounded JSON boundary, kept outside the geometry domain (R-11)."""
from hashlib import sha256
import json
from .domain.document import MAX_BYTES, fail, validate


def _canonical_validated(doc):
    """Encode an internally owned document that has already passed validate()."""
    result = (json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                         allow_nan=False)+'\n').encode('utf-8')
    if len(result) > MAX_BYTES:
        fail('Serialized model exceeds 8 MiB.')
    return result


def canonical(doc):
    return _canonical_validated(validate(doc))


def digest(doc):
    """Public content digest with the same validation boundary as canonical()."""
    return sha256(canonical(doc)).hexdigest()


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
