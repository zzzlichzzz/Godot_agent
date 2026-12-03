"""Pinned A1 metadata dialects do not replace real runtime observations."""
from copy import deepcopy
from importlib import import_module
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from . import test_reference as original
from . import runtime_path_capture as capture
from .observations import CORPUS, ROOT, cases


RUNTIME_CASES = [case for case in cases() if case['group'] == 'runtime' and
                 case['operation'] in ('request', 'finalize', 'log')]


def metadata_slots(case):
    if case['operation'] == 'log':
        return [(('result', 'initial', 'path'), ('user', 'logs', 'godot.log')),
                (('result', 'cursor', 'path'), ('user', 'logs', 'godot.log'))]
    prefix = ('result',) if case['operation'] == 'request' else ('result', 'envelopes')
    return [(prefix + ('pending', 'project_root'), ('project',)),
            (prefix + ('pending', 'log_cursor', 'path'), ('user', 'logs', 'godot.log'))]


def parent(value, path):
    for key in path[:-1]:
        value = value[key]
    return value


def spelled(case, observation, source, target):
    result = deepcopy(observation)
    for path, suffix in metadata_slots(case):
        container = parent(result, path)
        assert container[path[-1]] == '<sandbox>' + source + source.join(suffix)
        container[path[-1]] = '<sandbox>' + target + target.join(suffix)
    return result


@pytest.mark.parametrize('case', RUNTIME_CASES, ids=lambda case: case['id'])
def test_original_full_assertion_with_posix_runtime_metadata(case, tmp_path, monkeypatch):
    observe = original.observe
    calls = []

    def posix_observation(value, sandbox):
        assert value == case
        actual = spelled(value, observe(value, sandbox), os.sep, '/')
        calls.append(deepcopy(actual))
        return actual

    monkeypatch.setattr(original, 'observe', posix_observation)
    monkeypatch.setattr(original, 'os', SimpleNamespace(sep='/'), raising=False)
    original.test_native_parity(case, tmp_path)
    assert len(calls) == 1


def frozen(case):
    return json.loads((CORPUS / 'observations' / (case['id'] + '.json')).read_bytes())


def test_exact_runtime_scope_and_complete_reference_file_remain_mandatory():
    assert len(RUNTIME_CASES) == 18
    assert tuple(case['id'] for case in RUNTIME_CASES) == capture.PATH_IDS
    workflow = (ROOT / '.github/workflows/verification.yml').read_text('utf-8')
    for filename in ('test_reference.py', 'test_runtime_path_capture.py'):
        assert '--test tests/py/judge_a1/' + filename in workflow


@pytest.mark.parametrize('case', RUNTIME_CASES, ids=lambda case: case['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_transport_changes_only_declared_metadata_and_roundtrips(case, source, target):
    native = spelled(case, frozen(case), '\\', source)
    before = deepcopy(native)
    actual = capture.transport_runtime_metadata(
        case, native, source_separator=source, target_separator=target)
    assert native == before
    assert actual == spelled(case, before, source, target)
    assert capture.transport_runtime_metadata(
        case, actual, source_separator=target, target_separator=source) == before
    actual['before']['files'].clear()
    assert native == before


@pytest.mark.parametrize('case', RUNTIME_CASES, ids=lambda case: case['id'])
def test_path_shaped_payload_is_not_normalized(case):
    native = frozen(case)
    opaque = {'message': '<sandbox>\\project',
              'stack': ['<sandbox>/user/logs/godot.log', 'res://player.gd:4']}
    holder = native['result']['pending'] if case['operation'] == 'request' else native['result']
    holder['opaque'] = deepcopy(opaque)
    converted = capture.transport_runtime_metadata(
        case, native, source_separator='\\', target_separator='/')
    holder = converted['result']['pending'] if case['operation'] == 'request' else converted['result']
    assert holder['opaque'] == opaque
    assert capture.transport_runtime_metadata(
        case, converted, source_separator='/', target_separator='\\') == native
    assert converted != frozen(case)


@pytest.mark.parametrize('change', ['unknown_id', 'nonstring_id', 'operation', 'group',
                                    'action', 'extra', 'number_type'])
def test_changed_inputs_are_rejected(change):
    case = deepcopy(RUNTIME_CASES[0])
    if change == 'unknown_id':
        case['id'] = 'runtime-unknown'
    elif change == 'nonstring_id':
        case['id'] = []
    elif change in ('operation', 'group'):
        case[change] = 'unexpected'
    elif change == 'action':
        case['action']['scene'] = 'res://other.tscn'
    elif change == 'number_type':
        case['action']['timeout_ms'] = True
    else:
        case['extra'] = '<sandbox>\\project'
    with pytest.raises(ValueError):
        capture.transport_runtime_metadata(
            case, frozen(RUNTIME_CASES[0]), source_separator='\\', target_separator='/')


@pytest.mark.parametrize('name', ['manifest.json', 'catalog.json', 'observation'])
def test_changed_disk_provenance_is_rejected(name, tmp_path, monkeypatch):
    case = RUNTIME_CASES[0]
    private = tmp_path / 'private-capture'
    (private / 'observations').mkdir(parents=True)
    observation = 'observations/' + case['id'] + '.json'
    for filename in ('manifest.json', 'catalog.json', observation):
        shutil.copyfile(CORPUS / filename, private / filename)
    target = private / (observation if name == 'observation' else name)
    target.write_bytes(target.read_bytes() + b' ')
    before = {p.relative_to(private).as_posix(): p.read_bytes() for p in private.rglob('*') if p.is_file()}
    monkeypatch.setattr(capture, 'CORPUS', private)
    with pytest.raises(ValueError, match='provenance'):
        capture.transport_runtime_metadata(
            case, frozen(case), source_separator='\\', target_separator='/')
    assert before == {p.relative_to(private).as_posix(): p.read_bytes() for p in private.rglob('*') if p.is_file()}


@pytest.mark.parametrize('change', ['none', 'error', 'missing_snapshot', 'pending', 'state',
                                    'extra_envelope', 'cursor', 'missing_path', 'root', 'suffix'])
def test_unknown_carriers_roots_and_suffixes_are_rejected(change):
    case = RUNTIME_CASES[0]
    native = frozen(case)
    if change == 'none':
        native = None
    elif change == 'error':
        native['result'] = {'error': 'OSError', 'message': 'unexpected'}
    elif change == 'missing_snapshot':
        del native['before']
    elif change == 'pending':
        native['result']['pending'] = None
    elif change == 'state':
        native['result']['pending']['state'] = 'unexpected'
    elif change == 'extra_envelope':
        native['result']['extra'] = {}
    elif change == 'cursor':
        native['result']['pending']['log_cursor'] = None
    elif change == 'missing_path':
        del native['result']['pending']['log_cursor']['path']
    elif change == 'root':
        native['result']['pending']['project_root'] = 'C:\\foreign\\project'
    else:
        native['result']['pending']['log_cursor']['path'] = '<sandbox>\\user\\logs\\other.log'
    with pytest.raises(ValueError):
        capture.transport_runtime_metadata(
            case, native, source_separator='\\', target_separator='/')


@pytest.mark.parametrize('source,target', [('', '/'), ('/', '|'), ('//', '\\'), ('\\', None), ('/', '\\')])
def test_unknown_or_mismatched_separator_is_rejected(source, target):
    with pytest.raises(ValueError):
        capture.transport_runtime_metadata(
            RUNTIME_CASES[0], frozen(RUNTIME_CASES[0]),
            source_separator=source, target_separator=target)


@pytest.mark.parametrize('case', [case for case in RUNTIME_CASES if case['id'] in
                                 ('runtime-request', 'runtime-final-pass', 'runtime-log-append')],
                         ids=lambda case: case['id'])
@pytest.mark.parametrize('change', ['bytes', 'token_or_errors', 'action_or_offset',
                                    'report_or_available', 'other_path'])
def test_full_frozen_comparison_still_catches_payload_corruption(case, change, tmp_path, monkeypatch):
    observe = original.observe
    delivered = []

    def corrupted(value, sandbox):
        actual = observe(value, sandbox)
        result = actual['result']
        if change == 'bytes':
            actual['after']['files']['player.gd']['base64'] += 'AA=='
        elif value['operation'] == 'log':
            if change == 'token_or_errors':
                result['errors'][0]['message'] += ' changed'
            elif change == 'action_or_offset':
                result['cursor']['offset'] += 1
            elif change == 'report_or_available':
                result['available'] = not result['available']
            else:
                result['errors'][0]['stack'][0] = 'res://other.gd:4'
        else:
            envelopes = result if value['operation'] == 'request' else result['envelopes']
            if change == 'token_or_errors':
                envelopes['pending']['result_token'] = 'c' * 48
            elif change == 'action_or_offset':
                envelopes['pending']['action']['timeout_ms'] += 1
            elif change == 'report_or_available':
                if value['operation'] == 'request':
                    envelopes['game']['scene'] = 'res://other.tscn'
                else:
                    result['report']['passed'] = not result['report']['passed']
            else:
                envelopes['pending']['action']['scene'] = 'res://other.tscn'
        delivered.append(deepcopy(actual))
        return actual

    monkeypatch.setattr(original, 'observe', corrupted)
    with pytest.raises(AssertionError):
        original.test_native_parity(case, tmp_path)
    assert len(delivered) == 1


@pytest.mark.parametrize('case', RUNTIME_CASES, ids=lambda case: case['id'])
def test_unadapted_host_runtime_paths_and_log_payload(case, tmp_path, monkeypatch):
    runtime_operations = import_module('tests.py.judge_a1.runtime_operations')
    run = runtime_operations.run
    calls = []

    def checked(module, project, sandbox, value):
        assert value == case
        result = run(module, project, sandbox, value)
        log = sandbox / 'user/logs/godot.log'
        if value['operation'] == 'log':
            for key in ('initial', 'cursor'):
                cursor = result[key]
                assert cursor['path'] == str(log)
                assert Path(cursor['path']).is_absolute()
                assert cursor['offset'] == (0 if value['mode'] == 'missing' else 12)
                if log.exists():
                    assert os.path.samefile(cursor['path'], log)
            mode = value['mode']
            if mode in ('missing', 'deleted'):
                assert not log.exists()
            else:
                expected_bytes = b'old startup\n'
                if mode == 'append':
                    expected_bytes += value['delta'].encode('utf-8')
                elif mode == 'error_cap':
                    expected_bytes += b'ERROR: repeated\n' * 30
                elif mode == 'oversize':
                    expected_bytes += b'x' * (256 * 1024 + 1)
                elif mode == 'truncate':
                    expected_bytes = b'x'
                assert log.read_bytes() == expected_bytes
            assert result['available'] is (mode in ('append', 'error_cap'))
            expected_errors = ([{'message': 'SCRIPT ERROR: fixture failure', 'stack': ['res://player.gd:4']}]
                               if mode == 'append' else
                               [{'message': 'ERROR: repeated', 'stack': []}] * 25 if mode == 'error_cap' else [])
            assert result['errors'] == expected_errors
            assert result['invalid_cursor_errors'] == [] and result['invalid_cursor_available'] is False
        else:
            envelopes = result if value['operation'] == 'request' else result['envelopes']
            pending = envelopes['pending']
            assert pending['project_root'] == str(project)
            assert Path(pending['project_root']).is_absolute()
            assert os.path.samefile(pending['project_root'], project)
            assert pending['log_cursor']['path'] == str(log)
            assert pending['log_cursor']['offset'] == 0
            assert pending['log_cursor']['available'] is False
            assert pending['request_id'] == 'a' * 32 and pending['result_token'] == 'b' * 48
            assert 'result_token' not in envelopes['game']
        calls.append(True)
        return result

    monkeypatch.setattr(runtime_operations, 'run', checked)
    actual = original.observe(case, tmp_path / 'unadapted')
    assert len(calls) == 1 and actual['before'] == actual['after']
