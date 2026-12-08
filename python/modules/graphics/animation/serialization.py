"""Bounded animation JSON, deterministic bytes and duplicate-key rejection."""
import json
from python.kernel.errors import AppError
from python.modules.graphics.shared.serialization import _unique
from python.modules.graphics.shared.document import fail
from .domain.document import validate

MAX_SOURCE = 4*1024*1024


def canonical(doc):
    raw = (json.dumps(validate(doc), ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False)+'\n').encode('utf-8')
    if len(raw) > MAX_SOURCE: fail('Animation source exceeds 4 MiB')
    return raw


def parse(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_SOURCE: fail('Animation source exceeds 4 MiB')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
            parse_constant=lambda _: fail('Nonfinite animation JSON'))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise AppError('invalid_input', 'Invalid animation JSON') from exc
    return validate(doc)
