"""Storage path spelling is metadata, not journal bytes or filesystem identity."""
from copy import deepcopy
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.py.engine_cache import test_history_reference as reference
from tests.py.engine_cache import storage_path_capture as capture
from tests.py.engine_cache.observations import cases, observe, references, snapshot


STORAGE_IDS = ('history-001-storage-project', 'history-004-storage-user')
SAMPLES = [row for row in cases('history') if row['id'] in STORAGE_IDS]
assert len(SAMPLES) == len(STORAGE_IDS) == 2


def posix_metadata(observation):
    result = deepcopy(observation)
    result['result']['storage'] = result['result']['storage'].replace('\\', '/')
    return result


@pytest.mark.parametrize('row', SAMPLES, ids=lambda row: row['id'])
def test_complete_frozen_assertion_on_posix_storage_metadata(row, tmp_path, monkeypatch):
    actual = posix_metadata(observe(row['input'], tmp_path/'real'))
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    reference.test_history_corpus(row, tmp_path)


@pytest.mark.parametrize('row', SAMPLES, ids=lambda row: row['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_roundtrip_changes_only_declared_metadata(row, tmp_path, source, target):
    actual = posix_metadata(observe(row['input'], tmp_path/'real'))
    if source == '\\':
        actual = capture.transport_storage_metadata(row, actual, source_separator='/', target_separator=source)
    actual['before']['opaque'] = {'path': '<sandbox>/outside/a', 'resource': 'res://A.txt',
                                'error': 'denied <sandbox>/project/unchanged'}
    before = deepcopy(actual)
    value = capture.transport_storage_metadata(row, actual, source_separator=source, target_separator=target)
    assert actual == before and value is not actual
    assert capture.transport_storage_metadata(row, value, source_separator=target, target_separator=source) == actual
    value['result']['storage'] = actual['result']['storage']
    assert value == actual


@pytest.mark.parametrize('fault', ['id', 'unknown', 'group', 'action', 'storage', 'extra', 'answer', 'answer-type'])
def test_changed_record_rejected_without_mutation(tmp_path, fault):
    row = deepcopy(SAMPLES[0])
    actual = observe(row['input'], tmp_path/'real')
    if fault == 'id': row['id'] = []
    elif fault == 'unknown': row['id'] = 'history-unlisted-storage'
    elif fault in ('group', 'action', 'storage'): row['input'][fault] = 1
    elif fault == 'extra': row['input']['extra'] = True
    elif fault == 'answer': row['expected']['result']['storage'] = '<sandbox>/elsewhere'
    else: row['expected']['after']['files']['project/A.txt']['bytes'] = 26.0
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_storage_metadata(row, actual, source_separator=os.sep, target_separator='\\')
    assert actual == before


@pytest.mark.parametrize('fault', ['manifest', 'record'])
def test_changed_disk_provenance_rejected(tmp_path, monkeypatch, fault):
    row = SAMPLES[0]
    actual = observe(row['input'], tmp_path/'real')
    private = tmp_path/'private'
    (private/'cases').mkdir(parents=True)
    files = ['manifest.json', f"cases/{row['id']}.json"]
    for name in files:
        (private/name).write_bytes((capture.CORPUS/name).read_bytes())
    target = private/files[fault == 'record']
    target.write_bytes(target.read_bytes() + b'\n')
    monkeypatch.setattr(capture, 'CORPUS', private)
    before = deepcopy(actual)
    with pytest.raises(ValueError, match='provenance'):
        capture.transport_storage_metadata(row, actual, source_separator=os.sep, target_separator='\\')
    assert actual == before


@pytest.mark.parametrize('fault', ['observation', 'result', 'error', 'missing', 'extra', 'root', 'suffix', 'mixed', 'source', 'target'])
def test_unknown_carriers_rejected(tmp_path, fault):
    row = SAMPLES[0]
    actual = posix_metadata(observe(row['input'], tmp_path/'real'))
    if fault == 'observation': actual = []
    elif fault == 'result': actual['result'] = []
    elif fault == 'error': actual['result'] = {'error': 'OSError', 'message': 'failed'}
    elif fault == 'missing': actual['result'].pop('storage')
    elif fault == 'extra': actual['result']['absolute'] = '<sandbox>/project'
    elif fault == 'root': actual['result']['storage'] = '<sandbox>/outside/.agent_history'
    elif fault == 'suffix': actual['result']['storage'] = '<sandbox>/project/.AGENT_HISTORY'
    elif fault == 'mixed': actual['result']['storage'] = '<sandbox>/project\\.agent_history'
    before = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_storage_metadata(row, actual,
            source_separator=':' if fault == 'source' else '/',
            target_separator=':' if fault == 'target' else '\\')
    assert actual == before


@pytest.mark.parametrize('fault', ['before', 'after', 'hash', 'bytes', 'chain'])
def test_payload_corruption_still_fails_complete_frozen_assertion(tmp_path, monkeypatch, fault):
    row = SAMPLES[0]
    actual = posix_metadata(observe(row['input'], tmp_path/'real'))
    if fault in ('before', 'after'): actual[fault]['dirs'].append('foreign')
    elif fault == 'chain': actual['result']['new_chain_id'] = 'changed'
    else: actual['after']['files']['project/A.txt']['sha256' if fault == 'hash' else 'bytes'] = 'changed'
    before = deepcopy(actual)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    with pytest.raises(AssertionError):
        reference.test_history_corpus(row, tmp_path)
    assert actual == before


@pytest.mark.parametrize('row', SAMPLES, ids=lambda row: row['id'])
def test_unadapted_host_storage_is_absolute_and_has_real_identity(row, tmp_path):
    sandbox = tmp_path/'host'
    project = sandbox/'project'
    project.mkdir(parents=True)
    (project/'sentinel.txt').write_bytes(b'foreign\r\nbytes\xff')
    before = snapshot(sandbox)['files']
    with references(sandbox) as (modules, _):
        storage = modules['history_manager']
        assert storage.os is os
        if row['input']['storage'] == 'user':
            storage.set_storage_dir(str(sandbox/'user'))
        value = storage.get_storage_dir(str(project))
        expected = sandbox.joinpath(*capture.STORAGE_SUFFIXES[row['id']])
        assert value == str(expected) and os.path.isabs(value)
        assert os.path.samefile(value, expected) and (expected/'snapshots').is_dir()
        assert storage.new_chain_id() == '000000000001'
        assert storage.os is os
    assert snapshot(sandbox)['files'] == before


def test_capture_scope_and_workflow_are_explicit():
    assert set(capture.STORAGE_SUFFIXES) == set(STORAGE_IDS)
    text = (Path(__file__).resolve().parents[3]/'.github/workflows/verification.yml').read_text('utf-8')
    for target in ('tests/py/engine_cache/test_storage_path_capture.py', *(
            f'tests/py/engine_cache/test_history_reference.py::test_history_corpus[{identity}]'
            for identity in STORAGE_IDS)):
        assert '--test ' + target in text
