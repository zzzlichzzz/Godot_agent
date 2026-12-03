"""Reversible A2 refactor metadata, excluding physical case-only identities."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/assistant/judge/reference/A2'
PINS = {
    'manifest.json': '5a9a6025955c714842ef31db43dbfe6425884fcf6c03128048be436672286d99',
    'catalog.json': '0ce4f2bdc62d13d59594e0183a7ba01d509ceb005453a3660a3a6a6176df4185',
}
PATCHES = (('patch_file', 'scene.tscn', None),
           ('patch_file', 'scripts/reference.gd', None))
DIRECTORY = tuple(('move_file', 'scripts/' + name, 'moved/' + name)
                  for name in ('helper.gd', 'player.gd', 'reference.gd')) + PATCHES[:1]
FILES = {
    'file_refactor-references': (('reference', 'scene.tscn', None),
                                ('reference', 'scripts/reference.gd', None)),
    'file_refactor-references-addons': (('reference', 'scene.tscn', None),
        ('reference', 'addons/other/reference.gd', None),
        ('reference', 'scripts/reference.gd', None)),
    'file_refactor-references-self': (('reference', 'scene.tscn', None),
        ('reference', 'addons/godot_agent/reference.gd', None),
        ('reference', 'scripts/reference.gd', None)),
    'file_refactor-rename': (('move_file', 'scripts/player.gd', 'scripts/renamed.gd'),) + PATCHES,
    'file_refactor-move': (('move_file', 'scripts/player.gd', 'moved/player.gd'),) + PATCHES,
    'file_refactor-rename-no-references': (('move_file', 'scripts/player.gd', 'scripts/renamed.gd'),),
    'file_refactor-asset': (('move_file', 'assets/icon.png', 'assets/moved.png'),
                           ('move_file', 'assets/icon.png.import', 'assets/moved.png.import')),
    'file_refactor-scene': (('move_file', 'scene.tscn', 'moved.tscn'),
                           ('patch_file', 'project.godot', None)),
    'file_refactor-directory': DIRECTORY,
    'file_refactor-directory-via-file': DIRECTORY,
    'file_refactor-rename-crlf': (('move_file', 'scripts/player.gd', 'new/player.gd'),) + PATCHES,
    'file_refactor-rename-bom': (('move_file', 'scripts/player.gd', 'new/player.gd'),) + PATCHES,
    'file_refactor-rename-invalid-utf8': (('move_file', 'scripts/player.gd', 'new/player.gd'),) + PATCHES,
}


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(case, *, identities=None):
    identities = FILES if identities is None else identities
    documents = {}
    for name, digest in PINS.items():
        raw = (CORPUS / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('changed A2 refactor capture provenance: ' + name)
        documents[name] = json.loads(raw)
    if not isinstance(case, dict) or not isinstance(case.get('id'), str) or case['id'] not in identities:
        raise ValueError('unknown A2 refactor metadata capture')
    captured = [row for row in documents['catalog.json']['cases'] if row['id'] == case['id']]
    if len(captured) != 1 or _canonical(case) != _canonical(captured[0]) or case.get('group') != 'file_refactor':
        raise ValueError('changed A2 refactor metadata input')
    raw = (CORPUS / 'observations' / (case['id'] + '.json')).read_bytes()
    pin = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
           'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}
    if pin != documents['manifest.json']['observations'][case['id']]:
        raise ValueError('changed A2 refactor observation provenance')


def _groups(case, observation):
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'}:
        raise ValueError('A2 refactor metadata requires an observation')
    value = observation['result']
    if case['function'] == 'find_file_references':
        return [value]
    if not isinstance(value, dict) or set(value) != {'prepared', 'again'}:
        raise ValueError('A2 refactor metadata requires two genuine plans')
    groups = []
    for field in ('prepared', 'again'):
        plan = value[field]
        if not isinstance(plan, dict) or plan.get('action') != 'rename_file':
            raise ValueError('A2 refactor metadata requires a prepared plan')
        groups.append(plan.get('files'))
    return groups


def transport_refactor_metadata(case, observation, *, source_separator, target_separator):
    """Change only exact declared absolute slots after genuine find/prepare."""
    _validate(case)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported A2 refactor metadata separator')
    result = deepcopy(observation)
    specifications = FILES[case['id']]
    for files in _groups(case, result):
        if not isinstance(files, list) or len(files) != len(specifications):
            raise ValueError('unexpected A2 refactor metadata carriers')
        for item, (action, suffix, destination) in zip(files, specifications):
            if not isinstance(item, dict) or item.get('path') != 'res://' + suffix:
                raise ValueError('unexpected A2 refactor resource carrier')
            if (action == 'reference' and 'action' in item) or \
                    (action != 'reference' and item.get('action') != action):
                raise ValueError('unexpected A2 refactor action carrier')
            if destination is None and ('dest' in item or 'dest_absolute' in item):
                raise ValueError('undeclared A2 refactor destination metadata')
            if destination is not None and item.get('dest') != 'res://' + destination:
                raise ValueError('unexpected A2 refactor destination carrier')
            slots = [('absolute', suffix)]
            if destination is not None:
                slots.append(('dest_absolute', destination))
            for field, relative in slots:
                parts = ('project', *relative.split('/'))
                source = '<sandbox>' + source_separator + source_separator.join(parts)
                if item.get(field) != source:
                    raise ValueError('unexpected A2 refactor metadata root or suffix')
                item[field] = '<sandbox>' + target_separator + target_separator.join(parts)
    return result
