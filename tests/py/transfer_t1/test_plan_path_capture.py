"""Exact T1 metadata dialect transport, separate from native path semantics."""
from copy import deepcopy
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from . import test_native_tools as original
from . import observations
from . import plan_path_capture as capture


PATH_IDS = ('split-py-plan', 'node-rename', 'node-reparent', 'node-delete')
CASES = [case for case in original.REFERENCE['cases'] if case['id'] in PATH_IDS]


def test_all_four_records_and_both_test_files_remain_mandatory():
    assert tuple(case['id'] for case in CASES) == PATH_IDS
    assert set(capture.INPUTS) == set(PATH_IDS)
    workflow = (observations.ROOT / '.github/workflows/verification.yml').read_text('utf-8')
    for name in ('test_native_tools.py', 'test_plan_path_capture.py'):
        assert '--test tests/py/transfer_t1/' + name in workflow


def _slot(observation, case):
    value = observation['value']
    return (value, 'addon_dir') if case['id'] == 'split-py-plan' else (
        value['files'][0], 'absolute')


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_complete_frozen_assertion_accepts_posix_metadata(case, tmp_path):
    """Real IO/plan, but emitted metadata uses the other supported OS dialect."""
    observe = original.observe
    calls = []

    def posix_observation(input_case, sandbox):
        assert input_case == case
        actual = observe(input_case, sandbox)
        holder, key = _slot(actual, case)
        suffix = '/project' + ('' if case['id'] == 'split-py-plan' else '/level.tscn')
        assert holder[key].replace('\\', '/') == '<sandbox>' + suffix
        holder[key] = '<sandbox>' + suffix
        calls.append(deepcopy(actual))
        return actual

    with patch.object(original, 'observe', posix_observation), \
         patch.object(original, 'os', SimpleNamespace(sep='/'), create=True):
        original.test_native_case(case, tmp_path)
    assert len(calls) == 1


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'),
                                         ('/', '/'), ('\\', '\\')])
def test_transport_is_literal_local_and_reversible(case, source, target):
    frozen = deepcopy(original.REFERENCE['observations'][case['id']])
    native = deepcopy(frozen)
    holder, key = _slot(native, case)
    holder[key] = holder[key].replace('\\', source)
    before = deepcopy(native)
    result = capture.transport_plan_metadata(
        case, native, source_separator=source, target_separator=target)
    assert native == before
    expected = deepcopy(before)
    expected_holder, expected_key = _slot(expected, case)
    expected_holder[expected_key] = expected_holder[expected_key].replace(source, target)
    assert result == expected
    assert capture.transport_plan_metadata(
        case, result, source_separator=target, target_separator=source) == before
    result_holder, result_key = _slot(result, case)
    result_holder[result_key] = 'caller mutation'
    assert native == before
    assert original.REFERENCE['observations'][case['id']] == frozen


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_path_shaped_payload_is_never_globally_normalized(case):
    actual = deepcopy(original.REFERENCE['observations'][case['id']])
    payload = {'text': '<sandbox>\\project\\level.tscn',
               'list': ['<sandbox>/project', 'res://level.tscn']}
    actual['value']['opaque_payload'] = deepcopy(payload)
    converted = capture.transport_plan_metadata(
        case, actual, source_separator='\\', target_separator='/')
    assert converted['value']['opaque_payload'] == payload
    assert converted != original.REFERENCE['observations'][case['id']]
    assert capture.transport_plan_metadata(
        case, converted, source_separator='/', target_separator='\\') == actual


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
@pytest.mark.parametrize('mutation', ['hash', 'bytes', 'diff', 'other_path'])
def test_complete_comparison_still_catches_plan_corruption(case, mutation, tmp_path):
    observe = original.observe
    delivered = []

    def corrupted(input_case, sandbox):
        actual = observe(input_case, sandbox)
        value = actual['value']
        if case['id'] == 'split-py-plan':
            if mutation == 'hash':
                value['donor_sha256'] = '0' * 64
            elif mutation == 'bytes':
                value['modules'][0]['text'] += '# unrequested change\n'
            elif mutation == 'diff':
                value['refs']['counts']['import'] += 1
            else:
                value['facade']['rel'] = 'other.py'
        else:
            file = value['files'][0]
            if mutation == 'hash':
                file['before_hash'] = '0' * 64
            elif mutation == 'bytes':
                file['after_bytes']['base64'] = ''
            elif mutation == 'diff':
                file['diff']['added'] += 1
            else:
                value['scene_res'] = 'res://other.tscn'
        delivered.append(deepcopy(actual))
        return actual

    with patch.object(original, 'observe', corrupted), pytest.raises(AssertionError):
        original.test_native_case(case, tmp_path)
    assert len(delivered) == 1


@pytest.mark.parametrize('change', ['id', 'method', 'args', 'extra', 'type'])
def test_changed_capture_input_is_refused(change):
    case = deepcopy(CASES[0])
    if change == 'args':
        case['args'][1] = 'other.py'
    elif change == 'type':
        case['args'][0] = True
    else:
        case[change] = 'changed'
    with pytest.raises(ValueError):
        capture.transport_plan_metadata(case, {}, source_separator='\\',
                                        target_separator='/')


@pytest.mark.parametrize('case', [None, [], {'id': []}, {'id': True}])
def test_unknown_capture_identity_is_refused(case):
    with pytest.raises(ValueError, match='unknown T1 metadata capture'):
        capture.transport_plan_metadata(case, {}, source_separator='/',
                                        target_separator='\\')


@pytest.mark.parametrize('filename', ['reference.json', 'pins.json'])
def test_changed_private_capture_provenance_is_refused(filename, tmp_path, monkeypatch):
    for name in capture.PINS:
        (tmp_path / name).write_bytes((capture.CORPUS / name).read_bytes())
    path = tmp_path / filename
    path.write_bytes(path.read_bytes() + b'\n')
    monkeypatch.setattr(capture, 'CORPUS', tmp_path)
    with pytest.raises(ValueError, match='provenance'):
        capture.transport_plan_metadata(CASES[0], {}, source_separator='\\',
                                        target_separator='/')


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
@pytest.mark.parametrize('wrong', ['<sandbox>/other', '<sandbox>/project/../project',
                                 'C:\\foreign\\project', '<sandbox>/project2',
                                 '<sandbox>/project\\level.tscn'])
def test_unexpected_metadata_root_or_suffix_is_refused(case, wrong):
    actual = deepcopy(original.REFERENCE['observations'][case['id']])
    holder, key = _slot(actual, case)
    holder[key] = wrong
    before = deepcopy(actual)
    with pytest.raises(ValueError, match='root or suffix'):
        capture.transport_plan_metadata(case, actual, source_separator='/',
                                        target_separator='\\')
    assert actual == before


@pytest.mark.parametrize('source,target', [('', '\\'), ('/', '|'), ('//', '\\'),
                                         ('\\', '\n')])
def test_unsupported_separator_is_refused(source, target):
    with pytest.raises(ValueError, match='separator'):
        capture.transport_plan_metadata(CASES[0], {}, source_separator=source,
                                        target_separator=target)


@pytest.mark.parametrize('observation', [{}, {'error': 'PermissionError'},
                                       {'value': None}, {'value': {}, 'extra': 1}])
def test_errors_and_changed_containers_are_not_converted_to_success(observation):
    before = deepcopy(observation)
    with pytest.raises(ValueError, match='successful plan'):
        capture.transport_plan_metadata(CASES[0], observation,
                                        source_separator='/', target_separator='\\')
    assert observation == before


@pytest.mark.parametrize('change', ['extra_patch', 'missing_path', 'resource_path',
                                  'patch_action', 'files_type'])
def test_unexpected_patch_carrier_is_refused(change):
    case = next(case for case in CASES if case['id'] == 'node-rename')
    actual = deepcopy(original.REFERENCE['observations'][case['id']])
    value = actual['value']
    if change == 'extra_patch':
        value['files'].append(deepcopy(value['files'][0]))
    elif change == 'missing_path':
        value['files'][0].pop('absolute')
    elif change == 'resource_path':
        value['files'][0]['path'] = 'res://other.tscn'
    elif change == 'patch_action':
        value['files'][0]['action'] = 'delete_file'
    else:
        value['files'] = {}
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_plan_metadata(case, actual, source_separator='\\',
                                        target_separator='/')
    assert actual == before


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_unadapted_host_plan_keeps_real_absolute_identity(case, tmp_path):
    sandbox = tmp_path / 'native'
    normalize = observations.normalize
    seen = []

    def inspect(value, root):
        if isinstance(value, dict) and ('addon_dir' in value or 'files' in value):
            seen.append(deepcopy(value))
        return normalize(value, root)

    with patch.object(observations, 'normalize', inspect):
        actual = observations.observe(case, sandbox)
    assert len(seen) == 1
    raw_holder, key = _slot({'value': seen[0]}, case)
    expected = sandbox / 'project'
    if case['id'] != 'split-py-plan':
        expected /= 'level.tscn'
    assert raw_holder[key] == str(expected.resolve())
    assert Path(raw_holder[key]).is_absolute()
    assert Path(raw_holder[key]).samefile(expected)
    holder, key = _slot(actual, case)
    suffix = os.sep + 'project'
    if case['id'] != 'split-py-plan':
        suffix += os.sep + 'level.tscn'
    assert holder[key] == '<sandbox>' + suffix
