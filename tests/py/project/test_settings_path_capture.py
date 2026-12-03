"""Pinned settings metadata transport cannot hide changes to plans or policy."""
from copy import deepcopy
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests.py.project import test_project_settings_reference as reference
from tests.py.project import settings_path_capture as capture


PATH_IDS = (
    'settings-001-full-preview',
    'settings-002-valid-add_input_action',
    'settings-003-valid-add_input_event',
    'settings-004-valid-add_autoload',
    'settings-005-valid-remove_autoload',
    'settings-006-valid-set_main_scene',
    'settings-007-valid-set_layer_name',
    'settings-008-valid-set_display_settings',
    'settings-009-valid-mouse_button',
    'settings-010-valid-joypad_button',
    'settings-011-valid-joypad_motion',
    'settings-089-policy-external-valid-10',
    'settings-092-policy-self-valid-01',
    'settings-093-policy-external-valid-11',
    'settings-094-policy-self-valid-11',
)
ROWS = [row for row in reference.ROWS if row['id'] in PATH_IDS]


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_settings_complete_assertion_with_posix_metadata(row, tmp_path, monkeypatch):
    genuine = reference.observe

    def posix_metadata(*args, **kwargs):
        actual = genuine(*args, **kwargs)
        actual['result']['project_file'] = '<sandbox>/project/project.godot'
        return actual

    monkeypatch.setattr(reference, 'observe', posix_metadata)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'), raising=False)
    reference.test_project_settings_corpus(row, tmp_path)


def sample(row=ROWS[0]):
    record = reference.load(row)
    return record, deepcopy(record['expected'])


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_literal_roundtrip_and_nonmutation(row, source, target):
    record, actual = sample(row)
    actual['result']['project_file'] = '<sandbox>' + source + source.join(('project', 'project.godot'))
    original = deepcopy((row, record, actual))
    result = capture.transport_settings_metadata(row, record, actual,
        source_separator=source, target_separator=target)
    assert result['result']['project_file'] == '<sandbox>' + target + target.join(('project', 'project.godot'))
    restored = capture.transport_settings_metadata(row, record, result,
        source_separator=target, target_separator=source)
    assert json.dumps(restored, sort_keys=True) == json.dumps(actual, sort_keys=True)
    assert (row, record, actual) == original
    result['result']['public']['opaque'] = 'only result changes'
    assert (row, record, actual) == original


def test_opaque_path_shaped_payload_is_not_transported():
    row = ROWS[0]
    record, actual = sample(row)
    opaque = {'note': '<sandbox>\\project\\project.godot',
              'other': '<sandbox>/outside/project.godot', 'resource': 'res://project.godot'}
    actual['result']['opaque'] = deepcopy(opaque)
    actual['result']['normalized']['opaque'] = deepcopy(opaque)
    result = capture.transport_settings_metadata(row, record, actual,
        source_separator='\\', target_separator='/')
    assert result['result']['opaque'] == result['result']['normalized']['opaque'] == opaque
    result['result']['project_file'] = actual['result']['project_file']
    assert result == actual


@pytest.mark.parametrize('change', ['id', 'file', 'row-pin', 'group', 'input', 'answer', 'typed-input'])
def test_changed_identity_input_or_answer_is_rejected(change):
    row = deepcopy(ROWS[0])
    record, actual = sample(row)
    if change == 'id': row['id'] = 'settings-unknown'
    if change == 'file': row['file'] = '../manifest.json'
    if change == 'row-pin': row['bytes'] += 1
    if change == 'group': row['group'] = 'security'
    if change == 'input': record['input']['action']['summary'] = 'changed'
    if change == 'answer': record['expected']['result']['public']['prepare_in_editor'] = False
    if change == 'typed-input':
        record['input']['action']['operations'][1]['event']['physical'] = 1
    original = deepcopy((row, record, actual))
    with pytest.raises(ValueError):
        capture.transport_settings_metadata(row, record, actual,
            source_separator='\\', target_separator='/')
    assert (row, record, actual) == original


@pytest.mark.parametrize('name', ['manifest.json', ROWS[0]['file']])
def test_changed_copied_disk_provenance_is_rejected(name, tmp_path, monkeypatch):
    row = ROWS[0]
    record, actual = sample(row)
    corpus = tmp_path / 'private-corpus'
    corpus.mkdir()
    for file in ('manifest.json', row['file']):
        shutil.copyfile(capture.CORPUS / file, corpus / file)
    changed = corpus / name
    changed.write_bytes(changed.read_bytes() + b'\n')
    monkeypatch.setattr(capture, 'CORPUS', corpus)
    with pytest.raises(ValueError):
        capture.transport_settings_metadata(row, record, actual,
            source_separator='\\', target_separator='/')


@pytest.mark.parametrize('change', ['error', 'result', 'envelope', 'normalized', 'prepared',
    'public', 'kind', 'target', 'missing-path', 'root', 'suffix', 'mixed', 'relative'])
def test_unexpected_carriers_and_paths_fail_closed(change):
    row = ROWS[0]
    record, actual = sample(row)
    value = actual['result']
    if change == 'error': actual['result'] = {'error': 'OSError', 'message': 'failure'}
    if change == 'result': actual['result'] = []
    if change == 'envelope': actual['extra'] = True
    if change == 'normalized': value['normalized'] = []
    if change == 'prepared': value['prepared'] = []
    if change == 'public': value['public'] = []
    if change == 'kind': value['prepared']['kind'] = 'other'
    if change == 'target': value['prepared']['target'] = 'res://outside.godot'
    if change == 'missing-path': del value['project_file']
    if change == 'root': value['project_file'] = '<sandbox>\\project-extra\\project.godot'
    if change == 'suffix': value['project_file'] = '<sandbox>\\project\\other.godot'
    if change == 'mixed': value['project_file'] = '<sandbox>\\project/project.godot'
    if change == 'relative': value['project_file'] = 'project/project.godot'
    original = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_settings_metadata(row, record, actual,
            source_separator='\\', target_separator='/')
    assert actual == original


@pytest.mark.parametrize('source,target', [('', '/'), ('/', '|'), (None, '/'), ('\\\\', '/')])
def test_unsupported_separators_fail_closed(source, target):
    row = ROWS[0]
    record, actual = sample(row)
    with pytest.raises(ValueError):
        capture.transport_settings_metadata(row, record, actual,
            source_separator=source, target_separator=target)


@pytest.mark.parametrize('field', ['before', 'after', 'normalized', 'prepared.action',
    'prepared.state', 'prepared.before_hash', 'prepared.action_digest', 'prepared.action_id',
    'public.expected_project_hash', 'public.prepare_in_editor', 'public.action_digest',
    'public.action_id', 'reverse_digest'])
def test_payload_corruption_still_fails_complete_assertion(field, tmp_path, monkeypatch):
    genuine = reference.observe

    def corrupt(*args, **kwargs):
        actual = genuine(*args, **kwargs)
        actual['result']['project_file'] = '<sandbox>/project/project.godot'
        if field in ('before', 'after'):
            actual[field]['files']['project/project.godot'] = 'corrupted'
        elif field == 'normalized':
            actual['result']['normalized']['operations'][0]['name'] = 'corrupted'
        elif field == 'prepared.action':
            actual['result']['prepared']['action']['operations'][0]['name'] = 'corrupted'
        else:
            parts = field.split('.')
            owner = actual['result']
            for part in parts[:-1]: owner = owner[part]
            owner[parts[-1]] = False if parts[-1] == 'prepare_in_editor' else 'corrupted'
        return actual

    monkeypatch.setattr(reference, 'observe', corrupt)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    with pytest.raises(AssertionError):
        reference.test_project_settings_corpus(ROWS[0], tmp_path)


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_real_host_settings_path_and_preview(row, tmp_path, monkeypatch):
    operations = import_module('tests.py.project.operations')
    genuine = operations.run_operation
    seen = []

    def inspect(modules, case, root, sandbox):
        project_file = root / 'project.godot'
        raw = project_file.read_bytes()
        result = genuine(modules, case, root, sandbox)
        assert result['project_file'] == str(project_file.resolve())
        assert os.path.isabs(result['project_file'])
        assert Path(result['project_file']).samefile(project_file)
        prepared, public = result['prepared'], result['public']
        digest = hashlib.sha256(raw).hexdigest()
        assert prepared['before_hash'] == public['expected_project_hash'] == digest
        assert prepared['state'] == 'preview' and prepared['target'] == 'res://project.godot'
        assert prepared['kind'] == 'project_settings'
        assert prepared['action'] == result['normalized']
        assert prepared['action_digest'] == public['action_digest'] == result['reverse_digest']
        assert result['reverse_digest'] == modules['project_settings_actions'].canonical_digest(result['normalized'])
        assert prepared['action_id'] == public['action_id'] == '0123456789abcdef' * 2
        assert public['prepare_in_editor'] is True and 'action' not in public
        assert project_file.read_bytes() == raw
        seen.append(result['project_file'])
        return result

    monkeypatch.setattr(operations, 'run_operation', inspect)
    actual = reference.observe(reference.load(row)['input'], tmp_path / 'sandbox')
    assert len(seen) == 1
    assert actual['result']['project_file'] == '<sandbox>' + os.sep + os.sep.join(('project', 'project.godot'))
    assert actual['before'] == actual['after']


def test_registry_and_workflow_scope():
    assert tuple(capture.PATH_IDS) == PATH_IDS
    assert len(ROWS) == len(PATH_IDS) == 15
    workflow = (Path(__file__).resolve().parents[3] / '.github/workflows/verification.yml').read_text()
    for name in ('test_settings_path_capture.py', 'test_project_settings_reference.py'):
        assert '--test tests/py/project/' + name in workflow
