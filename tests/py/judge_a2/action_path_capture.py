"""Reversible pinned A2 action-path metadata, never action or IO emulation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/assistant/judge/reference/A2'
PINS = {
    'manifest.json': '5a9a6025955c714842ef31db43dbfe6425884fcf6c03128048be436672286d99',
    'catalog.json': '0ce4f2bdc62d13d59594e0183a7ba01d509ceb005453a3660a3a6a6176df4185',
}
PATH_SUFFIXES = {
    'scene_actions-prepare-add': 'scene.tscn',
    'scene_actions-all-operations': 'scene.tscn',
    'scene_actions-create': 'new.tscn',
    'scene_actions-bool-coercion': 'scene.tscn',
    'scene_actions-deferred-target': 'missing.tscn',
    'scene_actions-max-operations': 'scene.tscn',
    'resource_actions-set_property': 'data/resource.tres',
    'resource_actions-replace_reference': 'data/resource.tres',
    'resource_actions-animation_add_value_track': 'data/resource.tres',
    'resource_actions-sprite_frames_add_animation': 'data/resource.tres',
    'resource_actions-theme_set_item': 'data/resource.tres',
    'resource_actions-tileset_add_atlas_source': 'data/resource.tres',
    'resource_actions-dependency-dedup': 'data/resource.tres',
    'resource_actions-addon-allowed': 'addons/other/resource.tres',
    'resource_actions-missing-deferred': 'missing.tres',
    'resource_actions-max-operations': 'data/resource.tres',
}


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(case):
    documents = {}
    for name, digest in PINS.items():
        raw = (CORPUS / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('changed A2 action capture provenance: ' + name)
        documents[name] = json.loads(raw)
    if not isinstance(case, dict) or not isinstance(case.get('id'), str) or \
            case['id'] not in PATH_SUFFIXES:
        raise ValueError('unknown A2 action metadata capture')
    captured = [row for row in documents['catalog.json']['cases'] if row['id'] == case['id']]
    if len(captured) != 1 or _canonical(case) != _canonical(captured[0]) or \
            case.get('group') not in ('scene_actions', 'resource_actions'):
        raise ValueError('changed A2 action metadata input')
    raw = (CORPUS / 'observations' / (case['id'] + '.json')).read_bytes()
    pin = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
           'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}
    if pin != documents['manifest.json']['observations'][case['id']]:
        raise ValueError('changed A2 action observation provenance')


def transport_action_metadata(case, observation, *, source_separator, target_separator):
    """Translate only the two declared absolute slots after genuine execution."""
    _validate(case)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported A2 metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict):
        raise ValueError('A2 metadata requires an action observation')
    result = deepcopy(observation)
    suffix = PATH_SUFFIXES[case['id']]
    parts = ('project', *suffix.split('/'))
    source = '<sandbox>' + source_separator + source_separator.join(parts)
    target = '<sandbox>' + target_separator + target_separator.join(parts)
    resource_key = 'scene' if case['group'] == 'scene_actions' else 'resource'
    for field in ('normalized', 'normalized_again'):
        carrier = result['result'].get(field)
        if not isinstance(carrier, list) or len(carrier) != 2 or \
                not isinstance(carrier[0], dict) or \
                carrier[0].get(resource_key) != 'res://' + suffix or carrier[1] != source:
            raise ValueError('unexpected A2 action carrier, root or suffix')
        carrier[1] = target
    return result
