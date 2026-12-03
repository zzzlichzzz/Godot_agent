"""Case-only plans require real physical identity, not renamed expected fields."""
from copy import deepcopy
from contextlib import nullcontext
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from . import test_reference as reference
from . import case_identity_capture as capture
from .observations import HarnessInvocationError, cases, observe, snapshot

IDS = ('file_refactor-case-only', 'file_refactor-directory-case')
SAMPLES = [case for case in cases() if case['id'] in IDS]


def posix_metadata(actual):
    result = deepcopy(actual)
    for field in ('prepared', 'again'):
        for item in result['result'][field]['files']:
            for slot in ('absolute', 'dest_absolute'):
                if slot in item:
                    item[slot] = item[slot].replace('\\', '/')
    return result


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_complete_original_assertion_on_physical_identity_posix_metadata(case, tmp_path, monkeypatch):
    with capture.captured_case_identity(case, tmp_path/'real'):
        actual = posix_metadata(observe(case, tmp_path/'real'))
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    monkeypatch.setattr(reference, 'captured_case_identity', lambda *_: nullcontext())
    reference.test_native_parity(case, tmp_path)


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
@pytest.mark.parametrize('source,target', [('/', '/'), ('/', '\\'), ('\\', '/'), ('\\', '\\')])
def test_case_metadata_transport_roundtrip(case, source, target, tmp_path):
    with capture.captured_case_identity(case, tmp_path/'native'):
        native = observe(case, tmp_path/'native')
    carried = capture.transport_case_metadata(case, posix_metadata(native), source_separator='/', target_separator=source)
    original = deepcopy(carried)
    result = capture.transport_case_metadata(case, carried, source_separator=source, target_separator=target)
    assert capture.transport_case_metadata(case, result, source_separator=target, target_separator=source) == original
    assert carried == original
    assert result['before'] == native['before'] == result['after']


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_case_aliases_prove_identity_and_restore_fixture(case, tmp_path):
    sandbox = tmp_path/'native'
    with capture.captured_case_identity(case, sandbox) as trace:
        actual = observe(case, sandbox)
    assert len(trace) == 1
    assert actual['before'] == actual['after']
    for alias, target in capture.ALIASES[case['id']]:
        path = sandbox/'project'/alias
        assert not path.is_symlink()
        if path.exists():
            assert path.samefile(sandbox/'project'/target)


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_unadapted_native_case_preparation(case, tmp_path):
    original, identity = capture.read_operations.run, []

    def run(module, project, addon, observed):
        old, new = (project/case[key].removeprefix('res://') for key in ('old', 'new'))
        identity.append(new.exists() and new.samefile(old))
        return original(module, project, addon, observed)

    sandbox = tmp_path/'unadapted'
    with patch.object(capture.read_operations, 'run', run):
        actual = observe(case, sandbox)
    assert len(identity) == 1
    assert actual['before'] == actual['after']
    for group in capture._groups(case, actual):
        for item in group:
            for slot, resource in [('absolute', 'path'), ('dest_absolute', 'dest')]:
                if resource in item:
                    physical = (sandbox/'project'/item[resource].removeprefix('res://')).resolve()
                    assert item[slot] == str(physical).replace(str(sandbox), '<sandbox>')
    assert capture.read_operations.run is original
    if os.name != 'nt':
        assert identity == [False]


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
@pytest.mark.parametrize('damage', ['typed', 'expected', 'destination', 'root', 'mixed', 'missing', 'extra'])
def test_case_metadata_rejects_undeclared_input_or_carrier(case, damage, tmp_path):
    with capture.captured_case_identity(case, tmp_path/'native'):
        actual = observe(case, tmp_path/'native')
    value, observed = deepcopy(case), posix_metadata(actual)
    files = observed['result']['prepared']['files']
    if damage == 'typed':
        value['options']['force'] = True
    elif damage == 'expected':
        value['expected'] = 'untrusted answer'
    elif damage == 'destination':
        files[0]['dest_absolute'] = files[0]['dest_absolute'].replace('/scripts/', '/Scripts/')
    elif damage == 'root':
        files[0]['absolute'] = files[0]['absolute'].replace('<sandbox>', '<foreign>')
    elif damage == 'mixed':
        files[0]['absolute'] = files[0]['absolute'].replace('/project/', '\\project/')
    elif damage == 'missing':
        files[0].pop('absolute')
    else:
        files.append(deepcopy(files[0]))
    with pytest.raises(ValueError):
        capture.transport_case_metadata(value, observed, source_separator='/', target_separator='\\')


@pytest.mark.parametrize('damage', ['hash', 'content', 'requested_path', 'diff', 'after'])
def test_original_case_assertion_retains_payload_corruption(damage, tmp_path, monkeypatch):
    case = SAMPLES[0]
    with capture.captured_case_identity(case, tmp_path/'native'):
        native = observe(case, tmp_path/'native')
    observed = posix_metadata(native)
    files = observed['result']['prepared']['files']
    if damage == 'after':
        observed['after']['files']['scene.tscn']['base64'] = 'Y29ycnVwdA=='
    elif damage == 'requested_path':
        files[0]['dest'] = 'res://scripts/Other.gd'
    else:
        key = {'hash': 'before_hash', 'content': 'after_bytes', 'diff': 'diff'}[damage]
        files[1][key] = 'corrupt'
    monkeypatch.setattr(reference, 'observe', lambda *_: observed)
    monkeypatch.setattr(reference, 'captured_case_identity', lambda *_: nullcontext())
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    with pytest.raises((AssertionError, ValueError)):
        reference.test_native_parity(case, tmp_path/'replay')


def test_case_capture_rejects_missing_repeated_and_changed_calls(tmp_path):
    case, sandbox = SAMPLES[0], tmp_path/'native'
    genuine = capture.read_operations.run
    with pytest.raises(HarnessInvocationError):
        with capture.captured_case_identity(case, sandbox):
            pass
    with capture.captured_case_identity(case, sandbox):
        observe(case, sandbox)
        with pytest.raises(HarnessInvocationError):
            capture.read_operations.run(None, sandbox/'project', sandbox/'project/addons/godot_agent', case)
    assert capture.read_operations.run is genuine
    changed = deepcopy(case)
    changed['new'] = 'res://scripts/foreign.gd'
    fresh = tmp_path/'fresh'
    with pytest.raises(HarnessInvocationError):
        with capture.captured_case_identity(case, fresh):
            capture.read_operations.run(None, fresh/'project', fresh/'project/addons/godot_agent', changed)
    assert not fresh.exists()


def test_case_capture_rejects_existing_sandbox_and_restores_driver_on_failure(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        with capture.captured_case_identity(SAMPLES[0], tmp_path):
            pass

    def fail(*_):
        raise RuntimeError('genuine driver failure')

    monkeypatch.setattr(capture.read_operations, 'run', fail)
    sandbox = tmp_path/'failure'
    with pytest.raises(RuntimeError, match='genuine driver failure'):
        with capture.captured_case_identity(SAMPLES[0], sandbox):
            observe(SAMPLES[0], sandbox)
    assert capture.read_operations.run is fail
    assert snapshot(sandbox/'project')['files']['scripts/player.gd']
    for alias, target in capture.ALIASES[SAMPLES[0]['id']]:
        path = sandbox/'project'/alias
        assert not path.is_symlink()
        assert not path.exists() or path.samefile(sandbox/'project'/target)
