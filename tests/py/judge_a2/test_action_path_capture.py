"""Keep complete A2 action observations across explicit metadata dialects."""
from copy import deepcopy
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import re
import shutil
from types import SimpleNamespace

import pytest

from . import test_reference as reference
from .observations import cases, observe
from . import action_path_capture as capture

EXPECTED_IDS = (
    'scene_actions-prepare-add', 'scene_actions-all-operations',
    'scene_actions-create', 'scene_actions-bool-coercion',
    'scene_actions-deferred-target', 'scene_actions-max-operations',
    'resource_actions-set_property', 'resource_actions-replace_reference',
    'resource_actions-animation_add_value_track',
    'resource_actions-sprite_frames_add_animation',
    'resource_actions-theme_set_item', 'resource_actions-tileset_add_atlas_source',
    'resource_actions-dependency-dedup', 'resource_actions-addon-allowed',
    'resource_actions-missing-deferred', 'resource_actions-max-operations',
)
CASES = [case for case in cases() if case['id'] in EXPECTED_IDS]


def posix_observation(case, sandbox):
    actual = observe(case, sandbox)
    for field in ('normalized', 'normalized_again'):
        path = actual['result'][field][1]
        assert path.startswith('<sandbox>' + os.sep + 'project' + os.sep)
        actual['result'][field][1] = path.replace('\\', '/')
    return actual


@pytest.mark.parametrize('case', CASES, ids=lambda value: value['id'])
def test_original_full_assertion_with_posix_metadata(case, tmp_path, monkeypatch):
    monkeypatch.setattr(reference, 'observe', posix_observation)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'), raising=False)
    reference.test_native_parity(deepcopy(case), tmp_path)


def frozen(case):
    return json.loads((capture.CORPUS / 'observations' / (case['id'] + '.json')).read_bytes())


def literal_observation(case, separator):
    actual = frozen(case)
    for field in ('normalized', 'normalized_again'):
        original = actual['result'][field][1]
        assert original.startswith('<sandbox>\\project\\')
        actual['result'][field][1] = original.replace('\\', separator)
    return actual


@pytest.mark.parametrize('case', CASES, ids=lambda value: value['id'])
@pytest.mark.parametrize(('source', 'target'), [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_literal_transport_and_complete_roundtrip(case, source, target):
    actual = literal_observation(case, source)
    original = deepcopy(actual)
    converted = capture.transport_action_metadata(case, actual, source_separator=source,
                                                  target_separator=target)
    assert converted == literal_observation(case, target)
    assert actual == original and converted is not actual
    assert capture.transport_action_metadata(case, converted, source_separator=target,
                                             target_separator=source) == original


def test_opaque_paths_and_payload_are_not_transport_slots():
    case = CASES[0]
    actual = literal_observation(case, '/')
    payload = ['<sandbox>/project/scene.tscn', '<sandbox>\\project\\scene.tscn',
               'res://scene.tscn', 'user://logs/godot.log', {'base64': 'AA0K/w=='}]
    actual['result']['opaque'] = deepcopy(payload)
    actual['result']['normalized'][0]['opaque'] = deepcopy(payload)
    converted = capture.transport_action_metadata(case, actual, source_separator='/',
                                                  target_separator='\\')
    assert converted['result']['opaque'] == payload
    assert converted['result']['normalized'][0]['opaque'] == payload
    assert capture.transport_action_metadata(case, converted, source_separator='\\',
                                             target_separator='/') == actual


@pytest.mark.parametrize(('key', 'value'), [
    ('id', 'unknown'), ('id', 1), ('group', 'file_refactor'), ('action', {}),
    ('normalize_only', 1), ('files', {}),
])
def test_changed_input_is_rejected_without_mutation(key, value):
    case = deepcopy(CASES[0])
    case[key] = value
    actual = literal_observation(CASES[0], '/')
    before_case, before_actual = deepcopy(case), deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_action_metadata(case, actual, source_separator='/',
                                          target_separator='\\')
    assert case == before_case and actual == before_actual


def test_boolean_input_is_not_equal_to_integer():
    case = deepcopy(next(row for row in CASES if row['id'] == 'resource_actions-sprite_frames_add_animation'))
    actual = literal_observation(case, '/')
    case['action']['operations'][0]['loop'] = 1
    with pytest.raises(ValueError, match='input'):
        capture.transport_action_metadata(case, actual, source_separator='/',
                                          target_separator='\\')


@pytest.mark.parametrize('changed', ['manifest.json', 'catalog.json', 'observation'])
def test_changed_private_provenance_is_rejected(changed, tmp_path, monkeypatch):
    case = CASES[0]
    private = tmp_path / 'private-corpus'
    names = ['manifest.json', 'catalog.json', 'observations/' + case['id'] + '.json']
    for name in names:
        target = private / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(capture.CORPUS / name, target)
    path = private / (names[-1] if changed == 'observation' else changed)
    path.write_bytes(path.read_bytes() + b'\n')
    before = {name: (private / name).read_bytes() for name in names}
    actual = literal_observation(case, '/')
    monkeypatch.setattr(capture, 'CORPUS', private)
    with pytest.raises(ValueError, match='provenance'):
        capture.transport_action_metadata(case, actual, source_separator='/',
                                          target_separator='\\')
    assert {name: (private / name).read_bytes() for name in names} == before


@pytest.mark.parametrize(('slot', 'value'), [
    (('result',), {'error': 'OSError'}),
    (('result', 'normalized'), None),
    (('result', 'normalized_again'), []),
    (('result', 'normalized'), [{}, '<sandbox>/project/scene.tscn']),
    (('result', 'normalized', 1), '<sandbox>/other/scene.tscn'),
    (('result', 'normalized', 1), '<sandbox>/project/other.tscn'),
    (('result', 'normalized_again', 1), '<sandbox>/project/../scene.tscn'),
    (('result', 'normalized_again', 1), '<sandbox>\\project\\scene.tscn'),
    (('result', 'normalized', 1), 'res://scene.tscn'),
    (('result', 'normalized', 1), None),
])
def test_unexpected_carrier_or_path_is_rejected(slot, value):
    actual = literal_observation(CASES[0], '/')
    holder = actual
    for key in slot[:-1]:
        holder = holder[key]
    holder[slot[-1]] = deepcopy(value)
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_action_metadata(CASES[0], actual, source_separator='/',
                                          target_separator='\\')
    assert actual == before


@pytest.mark.parametrize(('source', 'target'), [('', '/'), ('/', ':'), ('//', '\\'), (None, '/')])
def test_unknown_separator_is_rejected(source, target):
    with pytest.raises(ValueError, match='separator'):
        capture.transport_action_metadata(CASES[0], literal_observation(CASES[0], '/'),
                                          source_separator=source, target_separator=target)


@pytest.mark.parametrize('slot', [
    ('result', 'digest'), ('result', 'summary', 0),
    ('result', 'prepared', 'before_hash'), ('result', 'prepared', 'action_id'),
    ('result', 'prepared', 'state'), ('result', 'prepared', 'action', 'scene'),
    ('result', 'public', 'expected_scene_hash'),
    ('result', 'prepared_again', 'action_digest'),
    ('result', 'normalized', 0, 'operations', 0, 'name'),
    ('result', 'normalized_again', 0, 'operations', 0, 'name'),
    ('before', 'files', 'scene.tscn'), ('after', 'files', 'scene.tscn'),
])
def test_payload_corruption_still_fails_complete_assertion(slot, tmp_path, monkeypatch):
    def corrupted(case, sandbox):
        actual = posix_observation(case, sandbox)
        holder = actual
        for key in slot[:-1]:
            holder = holder[key]
        holder[slot[-1]] = 'deliberately-corrupted-payload'
        return actual
    monkeypatch.setattr(reference, 'observe', corrupted)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    with pytest.raises(AssertionError):
        reference.test_native_parity(deepcopy(CASES[0]), tmp_path)


@pytest.mark.parametrize('case', CASES, ids=lambda value: value['id'])
def test_real_host_normalize_prepare_paths_and_no_effects(case, tmp_path, monkeypatch):
    operations = import_module('.action_operations', observe.__globals__['__package__'])
    genuine = operations.run
    seen = []

    def inspect_native(module, project, addon, input_case):
        value = genuine(module, project, addon, input_case)
        resource_key = 'scene' if case['group'] == 'scene_actions' else 'resource'
        relative = input_case['action'][resource_key].removeprefix('res://')
        target = project / relative
        canonical = value['normalized'][0]
        for field in ('normalized', 'normalized_again'):
            action, absolute = value[field]
            assert action == canonical and action[resource_key] == 'res://' + relative
            assert absolute == str(target.resolve()) and os.path.isabs(absolute)
            if target.exists():
                assert Path(absolute).samefile(target)
            else:
                assert case['id'] in {'scene_actions-create', 'scene_actions-deferred-target',
                                       'resource_actions-missing-deferred'}
                assert not Path(absolute).exists()
        if not case.get('normalize_only'):
            expected_hash = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
            for field in ('prepared', 'prepared_again'):
                prepared = value[field]
                assert prepared['action'] == canonical
                assert prepared['state'] == 'preview' and prepared['before_hash'] == expected_hash
                assert re.fullmatch('[0-9a-f]{32}', prepared['action_id'])
            key = 'expected_scene_hash' if resource_key == 'scene' else 'expected_resource_hash'
            assert value['public'][key] == (expected_hash or '')
            assert value['public']['prepare_in_editor'] is True
        seen.append(input_case['id'])
        return value

    monkeypatch.setattr(operations, 'run', inspect_native)
    actual = observe(deepcopy(case), tmp_path / 'unadapted')
    assert seen == [case['id']] and actual['before'] == actual['after']


def test_registry_and_push_keep_frozen_proofs_without_expanding_scope():
    assert tuple(capture.PATH_SUFFIXES) == EXPECTED_IDS
    assert len(CASES) == 16 and len(set(EXPECTED_IDS)) == 16
    assert all(row['group'] in ('scene_actions', 'resource_actions') for row in CASES)
    root = Path(__file__).resolve().parents[3]
    workflow = (root / '.github/workflows/verification.yml').read_text('utf-8')
    for target in ('tests/py/judge_a2/test_action_path_capture.py',
                   'tests/py/judge_a2/test_reference.py::test_verbatim_reference',
                   'tests/py/judge_a2/test_reference.py::test_native_corpus_integrity'):
        assert '--test ' + target in workflow
