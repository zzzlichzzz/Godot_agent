"""Reversible, pinned T1 plan metadata only; never a runtime path adapter."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/transfer/godot_tools'
PINS = {
    'reference.json': '3f097504272667dd6e3f46e74d60800e81c34d5ac293bfb06afc4eaecc4a97c2',
    'pins.json': '8b8107658d930f5eab914a8de0e01a0a24f86e179dac7b5ceca7969acd03940d',
}
INPUTS = {
    'split-py-plan': {'id': 'split-py-plan', 'module': 'split_refactor',
                      'method': 'plan_split', 'args': ['$project', 'target.py']},
    'node-rename': {'id': 'node-rename', 'module': 'node_refactor',
                    'method': 'prepare_node_rename',
                    'args': ['$project', 'res://level.tscn', '%Hero', 'Player']},
    'node-reparent': {'id': 'node-reparent', 'module': 'node_refactor',
                      'method': 'prepare_node_reparent',
                      'args': ['$project', 'res://level.tscn', 'Hero/Weapon', '.']},
    'node-delete': {'id': 'node-delete', 'module': 'node_refactor',
                    'method': 'prepare_node_deletion',
                    'args': ['$project', 'res://level.tscn', 'Hero/Weapon']},
}


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(case):
    reference = None
    for name, digest in PINS.items():
        raw = (CORPUS / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('changed T1 capture provenance: ' + name)
        if name == 'reference.json':
            reference = json.loads(raw)
    if not isinstance(case, dict) or not isinstance(case.get('id'), str) or \
            case['id'] not in INPUTS:
        raise ValueError('unknown T1 metadata capture')
    expected = INPUTS[case['id']]
    captured = [row for row in reference['cases'] if row['id'] == case['id']]
    if len(captured) != 1 or _canonical(case) != _canonical(expected) or \
            _canonical(captured[0]) != _canonical(expected):
        raise ValueError('changed T1 metadata input')


def transport_plan_metadata(case, observation, *, source_separator, target_separator):
    """Change one declared path slot; preserve every other value and the input."""
    _validate(case)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported T1 metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'value'} or \
            not isinstance(observation['value'], dict):
        raise ValueError('T1 metadata requires a successful plan')
    result = deepcopy(observation)
    value = result['value']
    parts = ['project']
    if case['id'] == 'split-py-plan':
        holder, key = value, 'addon_dir'
    else:
        files = value.get('files')
        if not isinstance(files, list) or len(files) != 1 or \
                not isinstance(files[0], dict) or \
                files[0].get('action') != 'patch_file' or \
                files[0].get('path') != 'res://level.tscn':
            raise ValueError('unexpected T1 metadata patch carrier')
        holder, key = files[0], 'absolute'
        parts.append('level.tscn')
    source = '<sandbox>' + source_separator + source_separator.join(parts)
    if holder.get(key) != source:
        raise ValueError('unexpected T1 metadata root or suffix')
    holder[key] = '<sandbox>' + target_separator + target_separator.join(parts)
    return result
