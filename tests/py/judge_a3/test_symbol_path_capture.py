"""Pinned symbol-plan metadata must not hide genuine patch or host differences."""
from copy import deepcopy
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import os

import pytest

from . import test_reference as reference
from . import symbol_path_capture as capture
from .observations import ROOT, cases, observe


PATH_IDS = frozenset((
    'kind-function', 'kind-class_name', 'kind-signal', 'kind-variable',
    'kind-const', 'kind-enum', 'kind-enum_member', 'search-comments',
    'unknown-probable-False', 'unknown-strict-True', 'unknown-probable-True',
    'dynamic-probable', 'class-API-string', 'class-ordinary-string',
    'override', 'override-self-call', 'grandchild', 'subclass-typed',
    'relative-extends', 'allowed-addon-override', 'nested-foreign-scope',
    'local-variable', 'nested-member', 'class-foreign-local-warning',
    'class-file-move', 'variable-instanced-scene', 'CRLF', 'BOM',
    'locator-correct-column', 'excluded-one-usage', 'excluded-invalid',
    'schema-coerced-mode', 'schema-nullable-boolean',
))
PATH_CASES = [case for case in cases() if case['id'] in PATH_IDS]


def posix_observe(case, sandbox):
    actual = observe(case, sandbox)
    for key in ('prepare_rename', 'prepare_rename_again'):
        for patch in actual['result'][key]['files']:
            assert patch['absolute'].startswith('<sandbox>' + os.sep + 'project' + os.sep)
            patch['absolute'] = patch['absolute'].replace(os.sep, '/')
    return actual


@pytest.mark.parametrize('case', PATH_CASES, ids=lambda case: case['id'])
def test_original_symbol_assertion_accepts_posix_metadata(case, tmp_path, monkeypatch):
    monkeypatch.setattr(reference, 'observe', posix_observe)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'), raising=False)
    reference.test_native_parity(deepcopy(case), tmp_path)


def frozen(case):
    return json.loads((capture.CORPUS / 'observations' / (case['id'] + '.json')).read_bytes())


def literal_dialect(observation, separator):
    result = deepcopy(observation)
    for key in ('prepare_rename', 'prepare_rename_again'):
        for patch in result['result'][key]['files']:
            patch['absolute'] = '<sandbox>' + separator + 'project' + separator + patch['path'][6:].replace('/', separator)
    return result


@pytest.mark.parametrize('case', PATH_CASES, ids=lambda case: case['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_literal_transport_roundtrip_and_nonmutation(case, source, target):
    historical = frozen(case)
    native = literal_dialect(historical, source)
    original = capture.canonical(native)
    actual = capture.transport_symbol_metadata(case, native, source_separator=source, target_separator=target)
    assert capture.canonical(actual) == capture.canonical(literal_dialect(historical, target))
    assert capture.canonical(capture.transport_symbol_metadata(
        case, actual, source_separator=target, target_separator=source)) == original
    assert capture.canonical(native) == original
    assert actual is not native and actual['result'] is not native['result']


def test_opaque_path_shaped_payload_is_preserved():
    case = PATH_CASES[0]
    native = literal_dialect(frozen(case), '/')
    opaque = {'absolute': '<sandbox>/project/src/combatant.gd',
              'path': 'res://src/combatant.gd', 'message': '<sandbox>\\project\\src\\combatant.gd'}
    native['result']['opaque'] = deepcopy(opaque)
    for key in ('prepare_rename', 'prepare_rename_again'):
        native['result'][key]['files'][0]['diff']['opaque'] = deepcopy(opaque)
    native['result']['public']['opaque'] = deepcopy(opaque)
    actual = capture.transport_symbol_metadata(case, native, source_separator='/', target_separator='\\')
    assert actual['result']['opaque'] == opaque
    assert actual['result']['public']['opaque'] == opaque
    assert actual['result']['prepare_rename']['files'][0]['diff']['opaque'] == opaque
    assert capture.canonical(capture.transport_symbol_metadata(
        case, actual, source_separator='\\', target_separator='/')) == capture.canonical(native)


@pytest.mark.parametrize('change', ['unknown', 'nonstring', 'missing', 'name', 'typed', 'extra'])
def test_changed_inputs_are_rejected(change):
    case = deepcopy(next(case for case in PATH_CASES if case['id'] == 'unknown-strict-True'))
    native = literal_dialect(frozen(case), '/')
    if change == 'unknown':
        case['id'] = 'unknown-receiver'
    elif change == 'nonstring':
        case['id'] = []
    elif change == 'missing':
        del case['id']
    elif change == 'name':
        case['input']['new_name'] = 'different'
    elif change == 'typed':
        assert case['input']['allow_unverified'] is True
        case['input']['allow_unverified'] = 1
    else:
        case['unexpected'] = None
    before = capture.canonical(native)
    with pytest.raises(ValueError):
        capture.transport_symbol_metadata(case, native, source_separator='/', target_separator='\\')
    assert capture.canonical(native) == before


@pytest.mark.parametrize('changed', ['manifest.json', 'catalog.json', 'observations/kind-function.json'])
def test_changed_disk_provenance_is_rejected(changed, tmp_path, monkeypatch):
    corpus = capture.CORPUS
    names = ['manifest.json', 'catalog.json', 'observations/kind-function.json']
    originals = {name: (corpus / name).read_bytes() for name in names}
    private = tmp_path / 'corpus'
    (private / 'observations').mkdir(parents=True)
    for name in names:
        shutil.copyfile(corpus / name, private / name)
    native = literal_dialect(frozen(PATH_CASES[0]), '/')
    (private / changed).write_bytes(originals[changed] + b' ')
    monkeypatch.setattr(capture, 'CORPUS', private)
    with pytest.raises(ValueError):
        capture.transport_symbol_metadata(PATH_CASES[0], native, source_separator='/', target_separator='\\')
    assert all((corpus / name).read_bytes() == raw for name, raw in originals.items())


@pytest.mark.parametrize('change', [
    'observation', 'result', 'missing-plan', 'error-plan', 'kind', 'files',
    'extra-file', 'missing-file', 'order', 'resource', 'missing-absolute',
])
def test_malformed_carriers_are_rejected_without_mutation(change):
    case = PATH_CASES[0]
    native = literal_dialect(frozen(case), '/')
    plan = native['result']['prepare_rename_again']
    if change == 'observation':
        native = []
    elif change == 'result':
        native['result'] = None
    elif change == 'missing-plan':
        del native['result']['prepare_rename_again']
    elif change == 'error-plan':
        native['result']['prepare_rename_again'] = {'error': 'UnsafeRenameError'}
    elif change == 'kind':
        plan['kind'] = False
    elif change == 'files':
        plan['files'] = {}
    elif change == 'extra-file':
        plan['files'].append(deepcopy(plan['files'][0]))
    elif change == 'missing-file':
        plan['files'].pop()
    elif change == 'order':
        plan['files'].reverse()
    elif change == 'resource':
        plan['files'][0]['path'] = 'res://elsewhere.gd'
    else:
        del plan['files'][0]['absolute']
    before = capture.canonical(native)
    with pytest.raises(ValueError):
        capture.transport_symbol_metadata(case, native, source_separator='/', target_separator='\\')
    assert capture.canonical(native) == before


@pytest.mark.parametrize('absolute', [
    '<sandbox>/other/src/combatant.gd', '<sandbox>/project/../src/combatant.gd',
    '<sandbox>/Project/src/combatant.gd', '/project/src/combatant.gd',
    '<sandbox>/project/src/combatant.gd/', '<sandbox>/project/src\\combatant.gd',
    '<sandbox>/project/src/other.gd', '<sandbox>//project/src/combatant.gd', None,
])
def test_unexpected_path_spelling_is_rejected(absolute):
    case = PATH_CASES[0]
    native = literal_dialect(frozen(case), '/')
    native['result']['prepare_rename_again']['files'][0]['absolute'] = absolute
    with pytest.raises(ValueError):
        capture.transport_symbol_metadata(case, native, source_separator='/', target_separator='\\')


@pytest.mark.parametrize('source,target', [('', '/'), ('/', ''), (None, '/'), ('/', None), ('::', '/'), ('/', '::')])
def test_unsupported_separators_are_rejected(source, target):
    with pytest.raises(ValueError):
        capture.transport_symbol_metadata(PATH_CASES[0], frozen(PATH_CASES[0]),
                                          source_separator=source, target_separator=target)


CORRUPTIONS = [
    (('before', 'unexpected'), True), (('after', 'unexpected'), True),
    (('result', 'find_references', 'action'), 'wrong-action'),
    (('result', 'analyze_rename', 'new_name'), 'other'),
    (('result', 'prepare_rename', 'files', 0, 'before_hash'), '0' * 64),
    (('result', 'prepare_rename', 'files', 0, 'before_bytes'), {'base64': 'AA=='}),
    (('result', 'prepare_rename', 'files', 0, 'after_bytes'), {'base64': 'AA=='}),
    (('result', 'prepare_rename', 'files', 0, 'diff', 'added'), 999),
    (('result', 'prepare_rename', 'files', 0, 'diff', 'path'), 'res://other.gd'),
    (('result', 'prepare_rename', 'files', 0, 'occurrences'), 999),
    (('result', 'prepare_rename', 'renamed_count'), 999),
    (('result', 'prepare_rename', 'warnings'), ['<sandbox>/project/payload']),
    (('result', 'public', 'file_count'), 999), (('result', 'diffs'), []),
    (('result', 'prepare_rename_again', 'files', 0, 'before_hash'), '1' * 64),
    (('result', 'prepare_rename', 'allow_unverified'), 0),
    (('result', 'prepare_rename', 'file_rename'), {'from': 'res://a.gd', 'to': 'res://b.gd'}),
    (('result', 'prepare_rename', 'unverified_details'), [['changed warning', True]]),
]


@pytest.mark.parametrize('path,value', CORRUPTIONS, ids=lambda value: str(value)[:80])
def test_payload_corruption_still_fails_complete_assertion(path, value, tmp_path, monkeypatch):
    def corrupted(case, sandbox):
        actual = posix_observe(case, sandbox)
        parent = actual
        for part in path[:-1]:
            parent = parent[part]
        parent[path[-1]] = deepcopy(value)
        return actual
    monkeypatch.setattr(reference, 'observe', corrupted)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    with pytest.raises(AssertionError):
        reference.test_native_parity(deepcopy(PATH_CASES[0]), tmp_path)


@pytest.mark.parametrize('case', PATH_CASES, ids=lambda case: case['id'])
def test_unadapted_host_symbol_plans(case, tmp_path, monkeypatch):
    real_subjects = observe.__globals__['subjects']
    seen = []
    @contextmanager
    def inspected_subjects(*args, **kwargs):
        with real_subjects(*args, **kwargs) as (facade, addon):
            class InspectedFacade:
                def __getattr__(self, name):
                    return getattr(facade, name)
                def prepare_rename(self, project, action, **options):
                    prepared = facade.prepare_rename(project, action, **options)
                    assert [item['path'][6:] for item in prepared['files']] == list(capture.PATH_SUFFIXES[case['id']])
                    for item in prepared['files']:
                        target = Path(project) / item['path'][6:]
                        assert Path(item['absolute']).is_absolute()
                        assert item['absolute'] == str(target.resolve())
                        assert os.path.samefile(item['absolute'], target)
                        raw = target.read_bytes()
                        assert item['before_bytes'] == raw
                        assert item['before_hash'] == sha256(raw).hexdigest()
                        assert isinstance(item['after_bytes'], bytes) and item['after_bytes'] != raw
                        assert item['diff']['path'] == item['path']
                        if raw.startswith(b'\xef\xbb\xbf'):
                            assert item['after_bytes'].startswith(b'\xef\xbb\xbf')
                        if b'\r\n' in raw:
                            assert item['after_bytes'].count(b'\r\n') == raw.count(b'\r\n')
                    if case['id'] == 'BOM':
                        assert any(item['before_bytes'].startswith(b'\xef\xbb\xbf') for item in prepared['files'])
                    if case['id'] == 'CRLF':
                        assert any(b'\r\n' in item['before_bytes'] for item in prepared['files'])
                    if prepared['file_rename']:
                        move = prepared['file_rename']
                        assert (Path(project) / move['from'][6:]).is_file()
                        assert not (Path(project) / move['to'][6:]).exists()
                    seen.append(deepcopy(prepared))
                    return prepared
            yield InspectedFacade(), addon
    monkeypatch.setitem(observe.__globals__, 'subjects', inspected_subjects)
    actual = observe(deepcopy(case), tmp_path / 'host')
    assert len(seen) == 2 and seen[0] == seen[1]
    assert actual['before'] == actual['after']


def test_registry_is_exact_and_push_keeps_reference_proofs():
    assert len(PATH_IDS) == len(PATH_CASES) == len(capture.PATH_SUFFIXES) == 33
    assert PATH_IDS == capture.PATH_SUFFIXES.keys()
    for case in PATH_CASES:
        for key in ('prepare_rename', 'prepare_rename_again'):
            patches = frozen(case)['result'][key]['files']
            assert [item['path'][6:] for item in patches] == list(capture.PATH_SUFFIXES[case['id']])
    workflow = (ROOT / '.github/workflows/verification.yml').read_text('utf-8')
    assert '--test tests/py/judge_a3/test_symbol_path_capture.py' in workflow
    assert '--test tests/py/judge_a3/test_reference.py' in workflow
