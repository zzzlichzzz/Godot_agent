"""Pinned refactor metadata transport and independent genuine host executions."""
from copy import deepcopy
import hashlib
from importlib import import_module
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from . import test_reference as reference
from .observations import cases, observe
from . import refactor_path_capture as capture


PATH_IDS = (
    'file_refactor-references', 'file_refactor-references-addons',
    'file_refactor-references-self', 'file_refactor-rename', 'file_refactor-move',
    'file_refactor-rename-no-references', 'file_refactor-asset',
    'file_refactor-scene', 'file_refactor-directory',
    'file_refactor-directory-via-file', 'file_refactor-rename-crlf',
    'file_refactor-rename-bom', 'file_refactor-rename-invalid-utf8',
)
SAMPLES = [case for case in cases() if case['id'] in PATH_IDS]
assert len(SAMPLES) == len(PATH_IDS) == 13


def _posix_metadata(observation):
    result = deepcopy(observation)
    value = result['result']
    groups = [value] if isinstance(value, list) else [value['prepared']['files'], value['again']['files']]
    for files in groups:
        for item in files:
            for field in ('absolute', 'dest_absolute'):
                if field in item:
                    assert item[field].startswith(('<sandbox>\\project\\', '<sandbox>/project/'))
                    item[field] = item[field].replace('\\', '/')
    return result


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_complete_original_refactor_assertion_on_posix_metadata(tmp_path, monkeypatch, case):
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    reference.test_native_parity(case, tmp_path)


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_literal_roundtrip_preserves_complete_payload(tmp_path, case, source, target):
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    if source == '\\':
        actual = capture.transport_refactor_metadata(case, actual, source_separator='/', target_separator=source)
    before = deepcopy(actual)
    value = capture.transport_refactor_metadata(case, actual, source_separator=source, target_separator=target)
    assert actual == before and value is not actual
    assert capture.transport_refactor_metadata(case, value, source_separator=target, target_separator=source) == actual
    left = capture._groups(case, actual)
    right = capture._groups(case, value)
    for originals, converted in zip(left, right):
        for original, item in zip(originals, converted):
            for field in original:
                expected = original[field].replace(source, target) if field in ('absolute', 'dest_absolute') else original[field]
                assert item[field] == expected


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_opaque_paths_and_errors_are_not_transport_slots(tmp_path, case):
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    for group in capture._groups(case, actual):
        for item in group:
            item['opaque'] = {'absolute': '<sandbox>/outside/opaque.gd',
                              'resource': 'res://Mixed/Case.gd',
                              'error': 'denied <sandbox>/project/unchanged'}
    before = deepcopy(actual)
    value = capture.transport_refactor_metadata(case, actual, source_separator='/', target_separator='\\')
    for originals, converted in zip(capture._groups(case, actual), capture._groups(case, value)):
        assert [item['opaque'] for item in originals] == [item['opaque'] for item in converted]
    assert actual == before


@pytest.mark.parametrize('fault', ['id', 'unknown', 'group', 'function', 'old', 'new', 'boolean-type'])
def test_changed_typed_input_is_rejected(tmp_path, fault):
    identifier = 'file_refactor-references-addons' if fault == 'boolean-type' else 'file_refactor-rename'
    case = deepcopy(next(case for case in SAMPLES if case['id'] == identifier))
    actual = observe(case, tmp_path / 'real')
    if fault == 'id': case['id'] = []
    elif fault == 'unknown': case['id'] = 'file_refactor-unlisted'
    elif fault == 'boolean-type': case['options']['allow_addons'] = 1
    else: case[fault] = 'changed'
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_refactor_metadata(case, actual, source_separator=os.sep, target_separator='\\')
    assert actual == before


@pytest.mark.parametrize('fault', ['manifest', 'catalog', 'observation'])
def test_changed_private_disk_provenance_is_rejected(tmp_path, monkeypatch, fault):
    case = SAMPLES[0]
    actual = observe(case, tmp_path / 'real')
    private = tmp_path / 'corpus'
    (private / 'observations').mkdir(parents=True)
    paths = ['manifest.json', 'catalog.json', 'observations/' + case['id'] + '.json']
    for name in paths:
        (private / name).write_bytes((capture.CORPUS / name).read_bytes())
    name = {'manifest': paths[0], 'catalog': paths[1], 'observation': paths[2]}[fault]
    with (private / name).open('ab') as stream: stream.write(b' ')
    monkeypatch.setattr(capture, 'CORPUS', private)
    before = deepcopy(actual)
    with pytest.raises(ValueError, match='provenance'):
        capture.transport_refactor_metadata(case, actual, source_separator=os.sep, target_separator='\\')
    assert actual == before


@pytest.mark.parametrize('identifier', ['file_refactor-case-only', 'file_refactor-directory-case'])
def test_case_only_identity_cannot_enter_separator_transport(tmp_path, identifier):
    case = next(case for case in cases() if case['id'] == identifier)
    actual = observe(case, tmp_path / 'real')
    with pytest.raises(ValueError, match='unknown'):
        capture.transport_refactor_metadata(case, actual, source_separator=os.sep, target_separator='\\')


@pytest.mark.parametrize('fault', ['observation', 'result', 'error', 'plan', 'missing', 'extra',
    'order', 'action', 'resource', 'destination', 'undeclared', 'root', 'suffix', 'mixed', 'separator'])
def test_malformed_carriers_and_paths_fail_without_mutation(tmp_path, fault):
    case = next(case for case in SAMPLES if case['id'] == 'file_refactor-rename')
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    files = actual['result']['prepared']['files']
    if fault == 'observation': actual = []
    elif fault == 'result': actual['result'] = []
    elif fault == 'error': actual['result'] = {'error': 'OSError', 'message': 'failed'}
    elif fault == 'plan': actual['result']['again'] = {'error': 'OSError'}
    elif fault == 'missing': files.pop()
    elif fault == 'extra': files.append(deepcopy(files[0]))
    elif fault == 'order': files.reverse()
    elif fault == 'action': files[0]['action'] = 'patch_file'
    elif fault == 'resource': files[0]['path'] = 'res://Other.gd'
    elif fault == 'destination': files[0]['dest'] = 'res://Other.gd'
    elif fault == 'undeclared': files[1]['dest_absolute'] = '<sandbox>/project/other.gd'
    elif fault == 'root': files[0]['absolute'] = '<sandbox>/outside/scripts/player.gd'
    elif fault == 'suffix': files[0]['dest_absolute'] = '<sandbox>/project/scripts/Renamed.gd'
    elif fault == 'mixed': files[0]['absolute'] = '<sandbox>/project\\scripts/player.gd'
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_refactor_metadata(case, actual, source_separator=':' if fault == 'separator' else '/', target_separator='\\')
    assert actual == before


PAYLOAD_FAULTS = ('before-snapshot', 'after-snapshot', 'before-bytes', 'after-bytes', 'hash',
    'diff', 'occurrences', 'reference-count', 'affected', 'requested-path', 'update-references',
    'again-payload', 'hit-count', 'hit-raw', 'hit-text', 'hit-bom', 'companion', 'moved-files')


@pytest.mark.parametrize('fault', PAYLOAD_FAULTS)
def test_payload_corruption_still_fails_complete_original_assertion(tmp_path, monkeypatch, fault):
    identifier = ('file_refactor-references' if fault.startswith('hit-') else
                  'file_refactor-asset' if fault == 'companion' else
                  'file_refactor-directory' if fault == 'moved-files' else 'file_refactor-rename')
    case = next(case for case in SAMPLES if case['id'] == identifier)
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    if fault in ('before-snapshot', 'after-snapshot'):
        actual[fault.split('-')[0]]['files']['foreign.gd'] = 'changed'
    elif fault.startswith('hit-'):
        item = actual['result'][0]
        if fault == 'hit-count': item['occurrences'] += 1
        elif fault == 'hit-raw': item['raw']['base64'] = 'Y2hhbmdlZA=='
        elif fault == 'hit-text': item['text'] += 'changed'
        else: item['bom'] = not item['bom']
    else:
        plan = actual['result']['prepared']; item = plan['files'][0]
        if fault == 'before-bytes': item['before_bytes']['base64'] = 'Y2hhbmdlZA=='
        elif fault == 'after-bytes': item['after_bytes']['base64'] = 'Y2hhbmdlZA=='
        elif fault == 'hash': item['before_hash'] = '0' * 64
        elif fault == 'diff': item['diff'] = {'text': 'changed'}
        elif fault == 'occurrences': item['occurrences'] += 1
        elif fault == 'reference-count': plan['reference_count'] += 1
        elif fault == 'affected': plan['affected_paths'].append('res://foreign.gd')
        elif fault == 'requested-path': plan['new_path'] = 'res://foreign.gd'
        elif fault == 'update-references': plan['update_references'] = False
        elif fault == 'again-payload': actual['result']['again']['files'][0]['before_hash'] = '0' * 64
        elif fault == 'companion': plan['files'][1]['is_companion'] = False
        else: plan['moved_files'] = {}
    before = deepcopy(actual)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    with pytest.raises(AssertionError): reference.test_native_parity(case, tmp_path)
    assert actual == before


@pytest.mark.parametrize('case', SAMPLES, ids=lambda case: case['id'])
def test_real_host_refactor_paths_raw_bytes_identity_and_no_effects(tmp_path, monkeypatch, case):
    operations = import_module('.read_operations', observe.__globals__['__package__'])
    genuine = operations.run
    seen = []

    def record(module, project, addon, input_case):
        root = Path(project)
        measured = []
        for action, suffix, destination in capture.FILES[case['id']]:
            source = root / suffix
            target = root / destination if destination is not None else None
            measured.append((source, source.resolve(), source.read_bytes(), target,
                             target.resolve() if target is not None else None,
                             target.exists() if target is not None else None))
        value = genuine(module, project, addon, input_case)
        seen.append((deepcopy(value), measured))
        return value

    monkeypatch.setattr(operations, 'run', record)
    observation = observe(case, tmp_path / 'real')
    assert len(seen) == 1 and observation['before'] == observation['after']
    value, measured = seen[0]
    if isinstance(value, list): groups = [value]
    else:
        assert value['prepared'] == value['again']
        groups = [value['prepared']['files'], value['again']['files']]
        assert value['prepared']['old_path'] == case['old'] and value['prepared']['new_path'] == case['new']
    for group in groups:
        assert len(group) == len(measured)
        for item, specification, measurement in zip(group, capture.FILES[case['id']], measured):
            action, suffix, destination = specification
            source, absolute, raw, target, target_absolute, existed = measurement
            assert item['absolute'] == str(absolute) and os.path.isabs(item['absolute'])
            assert os.path.samefile(source, item['absolute']) and source.read_bytes() == raw
            assert item['path'] == 'res://' + suffix
            if action == 'reference':
                assert item['raw'] == raw and item['text'] == raw.decode('utf-8-sig')
                assert item['occurrences'] > 0
                if suffix.startswith('addons/other/'): assert case['options']['allow_addons'] is True
                if suffix.startswith('addons/godot_agent/'): assert case['options']['allow_self_edit'] is True
            else:
                assert item['before_bytes'] == raw and item['before_hash'] == hashlib.sha256(raw).hexdigest()
                assert isinstance(item['after_bytes'], bytes)
                if destination is not None:
                    assert existed is False and not target.exists()
                    assert item['dest_absolute'] == str(target_absolute) and os.path.isabs(item['dest_absolute'])
                    assert item['dest'] == 'res://' + destination
                    if case['id'].endswith(('crlf', 'bom', 'invalid-utf8')) and suffix == 'scripts/player.gd':
                        assert item['after_bytes'] == raw
                        if case['id'].endswith('crlf'): assert b'\r\n' in raw
                        elif case['id'].endswith('bom'): assert raw.startswith(b'\xef\xbb\xbf')
                        else: assert b'\xff' in raw


def test_registry_and_workflow_preserve_refactor_proof_scope():
    assert set(capture.FILES) == set(PATH_IDS)
    assert not {'file_refactor-case-only', 'file_refactor-directory-case'} & set(capture.FILES)
    text = (Path(__file__).resolve().parents[3] / '.github/workflows/verification.yml').read_text('utf-8')
    for target in ('tests/py/judge_a2/test_refactor_path_capture.py',
                   'tests/py/judge_a2/test_reference.py::test_verbatim_reference',
                   'tests/py/judge_a2/test_reference.py::test_native_corpus_integrity'):
        assert '--test ' + target in text


@pytest.mark.parametrize('identifier', ['file_refactor-references-addons', 'file_refactor-references-self'])
def test_reference_fixture_order_is_independent_of_host_enumeration(tmp_path, monkeypatch, identifier):
    case = next(case for case in SAMPLES if case['id'] == identifier)
    genuine_walk = os.walk

    def unordered_walk(*args, **kwargs):
        for root, directories, names in genuine_walk(*args, **kwargs):
            directories[:] = sorted(directories, reverse=True)
            yield root, directories, sorted(names, reverse=True)

    monkeypatch.setattr(os, 'walk', unordered_walk)
    actual = _posix_metadata(observe(case, tmp_path / 'real'))
    assert [item['path'] for item in actual['result']] == [
        'res://' + suffix for _, suffix, _ in capture.FILES[identifier]]
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    reference.test_native_parity(case, tmp_path)
