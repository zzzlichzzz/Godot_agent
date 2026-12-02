"""Explicit D131 report metadata; original A3 inputs and observations stay pinned."""
from copy import deepcopy
from hashlib import sha256
import json

from .observations import CORPUS


INCLUDED_CASES = frozenset(('unknown-strict-True', 'unknown-probable-True'))
INCLUDED_NOTE = 'res://src/unknown.gd:3:9 — не удалось доказать тип ресивера «target»'
OLD_INCLUDED_NOTE = INCLUDED_NOTE + ': добавь аннотацию типа, и ссылка переименуется сама'
EXCLUDED_NOTE = 'res://src/unknown.gd:3:9 — ссылка не доказана, имя не переименовано'


def canonical(value):
    """Unlike Python equality, distinguish a JSON boolean from an integer."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def pinned_json(path, expected):
    raw = path.read_bytes()
    assert dict(bytes=len(raw), sha256=sha256(raw).hexdigest(),
                LF=raw.count(b'\n'), CRLF=raw.count(b'\r\n')) == expected
    return json.loads(raw.decode('utf-8'))


def current_expected(case, historical):
    manifest = json.loads((CORPUS / 'manifest.json').read_text(encoding='utf-8'))
    catalog = pinned_json(CORPUS / 'catalog.json', manifest['catalog'])
    original = next((row for row in catalog['cases'] if row['id'] == case.get('id')), None)
    assert original is not None, 'Not an original A3 case'
    assert canonical(case) == canonical(original), 'Historical A3 input changed'
    name = case['id'] + '.json'
    frozen = pinned_json(CORPUS / 'observations' / name, manifest['observations'][case['id']])
    assert canonical(historical) == canonical(frozen), 'Historical A3 expectation changed'
    expected = deepcopy(historical)
    if not isinstance(expected['result'], dict):
        return expected
    for key in ('prepare_rename', 'prepare_rename_again'):
        prepared = expected['result'].get(key)
        if not isinstance(prepared, dict) or 'files' not in prepared:
            continue  # Refusals and non-prepare operations retain every old field.
        assert 'unverified_details' not in prepared
        notes = prepared['unverified_references']
        if notes:
            if case['id'] in INCLUDED_CASES:
                assert case['input']['allow_unverified'] is True
                assert notes == [OLD_INCLUDED_NOTE]
                notes = prepared['unverified_references'] = [INCLUDED_NOTE]
                included = True
            else:
                assert case['id'] == 'unknown-probable-False'
                assert case['input']['allow_unverified'] is False
                assert notes == [EXCLUDED_NOTE]
                included = False
            prepared['unverified_details'] = [[note, included] for note in notes]
        else:
            prepared['unverified_details'] = []
    if case['id'] in INCLUDED_CASES:
        public = expected['result']['public']
        assert public['unverified_references'] == [OLD_INCLUDED_NOTE]
        public['unverified_references'] = [INCLUDED_NOTE]
    return expected
