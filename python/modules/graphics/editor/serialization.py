"""Bounded deterministic Graphics source codec; domain validation remains IO-free."""
import json
from python.kernel.errors import AppError
from .domain.document import MAX_SOURCE, fail, validate


def canonical(doc):
    raw = (json.dumps(validate(doc), ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)+'\n').encode('utf-8')
    if len(raw) > MAX_SOURCE: fail('Graphics source exceeds 8 MiB')
    return raw


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result: fail('Duplicate graphics JSON key')
        result[key] = value
    return result


def parse(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_SOURCE: fail('Graphics source exceeds 8 MiB')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                         parse_constant=lambda _: fail('Non-finite graphics value'))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise AppError('invalid_input', 'Invalid graphics JSON') from exc
    return validate(doc)
