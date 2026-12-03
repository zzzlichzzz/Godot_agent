"""Frozen Windows text IO and unadapted host journal semantics stay distinct."""
from contextlib import contextmanager
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tests.py.engine_cache import observations
from tests.py.engine_cache import history_operations, journal_capture
from tests.py.engine_cache.test_history_reference import test_history_corpus as check_frozen_history


ATOMIC_IDS = (
    'history-017-atomic-True-None',
    'history-018-atomic-True-fsync',
    'history-019-atomic-True-replace',
    'history-020-atomic-False-None',
    'history-021-atomic-False-fsync',
    'history-022-atomic-False-replace',
)


class LFTextHost:
    """Use real IO with POSIX default newlines even when running on Windows."""
    def __init__(self, delegate):
        self.delegate = delegate
        self.opens = []

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def fdopen(self, fd, mode, **kwargs):
        self.opens.append((mode, dict(kwargs)))
        kwargs.setdefault('newline', '\n')
        return self.delegate.fdopen(fd, mode, **kwargs)


@pytest.mark.parametrize('identity', ATOMIC_IDS)
def test_atomic_capture_reproduces_text_io_before_observation(identity, tmp_path, monkeypatch):
    row = next(row for row in observations.cases('history') if row['id'] == identity)
    real_references = observations.references
    host = LFTextHost(os)

    @contextmanager
    def references(sandbox, native=None):
        with real_references(sandbox, native) as (modules, data_source):
            with patch.object(modules['history_manager'], 'os', host):
                yield modules, data_source

    monkeypatch.setattr(observations, 'references', references)
    check_frozen_history(row, tmp_path)
    assert host.opens == [('w', {'encoding': 'utf-8', 'newline': '\r\n'})]


def atomic_row():
    return next(row for row in observations.cases('history') if row['id'] == ATOMIC_IDS[0])


@pytest.mark.parametrize('change', ['id', 'input', 'input_type', 'extra_input', 'answer', 'answer_type'])
def test_capture_rejects_changed_record_before_effects(change, tmp_path):
    row = copy.deepcopy(atomic_row())
    if change == 'id':
        row['id'] = 'unknown'
    elif change == 'input':
        row['input']['exists'] = False
    elif change == 'input_type':
        row['input']['exists'] = 1
    elif change == 'extra_input':
        row['input']['extra'] = True
    elif change == 'answer':
        row['expected']['result']['after'] = None
    else:
        row['expected']['result']['preserved'] = 0
    before = observations.snapshot(tmp_path)
    original = history_operations.run_history
    with pytest.raises(ValueError), journal_capture.captured_atomic_journal(row, tmp_path/'owned'):
        pytest.fail('changed record was accepted')
    assert history_operations.run_history is original
    assert observations.snapshot(tmp_path) == before


@pytest.mark.parametrize('changed_file', ['record', 'manifest'])
def test_capture_checks_pinned_disk_provenance(changed_file, tmp_path, monkeypatch):
    row = atomic_row()
    corpus = tmp_path/'private-corpus'
    (corpus/'cases').mkdir(parents=True)
    name = f"cases/{row['id']}.json"
    shutil.copyfile(journal_capture.CORPUS/'manifest.json', corpus/'manifest.json')
    shutil.copyfile(journal_capture.CORPUS/name, corpus/name)
    target = corpus/name if changed_file == 'record' else corpus/'manifest.json'
    target.write_bytes(target.read_bytes() + b'\n')
    monkeypatch.setattr(journal_capture, 'CORPUS', corpus)
    before = observations.snapshot(tmp_path)
    with pytest.raises(ValueError), journal_capture.captured_atomic_journal(row, tmp_path/'owned'):
        pytest.fail('changed disk provenance was accepted')
    assert observations.snapshot(tmp_path) == before


@pytest.mark.parametrize('location', ['repository', 'repository_parent', 'existing'])
def test_capture_refuses_nonowned_sandbox(location, tmp_path):
    sandbox = {'repository': observations.ROOT,
               'repository_parent': observations.ROOT.parent,
               'existing': tmp_path}[location]
    before = observations.snapshot(tmp_path)
    with pytest.raises(ValueError), journal_capture.captured_atomic_journal(atomic_row(), sandbox):
        pytest.fail('nonowned sandbox was accepted')
    assert observations.snapshot(tmp_path) == before


@pytest.mark.parametrize('invocation', ['missing', 'project', 'input', 'record_mutation', 'repeat'])
def test_capture_requires_exact_single_invocation(invocation, tmp_path):
    row = atomic_row()
    sandbox = tmp_path/'owned'
    original = history_operations.run_history
    original_fdopen = os.fdopen
    with pytest.raises(observations.CaptureInvocationError):
        with journal_capture.captured_atomic_journal(row, sandbox):
            if invocation == 'missing':
                pass
            elif invocation == 'repeat':
                observations.observe(row['input'], sandbox)
                history_operations.run_history(SimpleNamespace(os=os), sandbox/'project', row['input'])
            elif invocation == 'record_mutation':
                row['input']['exists'] = False
                history_operations.run_history(SimpleNamespace(os=os), sandbox/'project', row['input'])
            else:
                project = sandbox/'other' if invocation == 'project' else sandbox/'project'
                case = row['input'] if invocation == 'project' else {**row['input'], 'exists': False}
                history_operations.run_history(SimpleNamespace(os=os), project, case)
    assert history_operations.run_history is original
    assert os.fdopen is original_fdopen


@pytest.mark.parametrize('deviation', ['mode', 'encoding', 'newline', 'foreign_descriptor', 'repeat'])
def test_text_port_refuses_unknown_calls_without_writing(deviation, tmp_path):
    parent = tmp_path/'journal'
    parent.mkdir()
    descriptor, name = tempfile.mkstemp(prefix='.journal-', suffix='.tmp', dir=parent)
    foreign = os.open(str(tmp_path/'foreign'), os.O_CREAT | os.O_RDWR)
    host = LFTextHost(os)
    view = journal_capture._WindowsJournalText(host, parent)
    try:
        if deviation == 'repeat':
            with view.fdopen(os.dup(descriptor), 'w', encoding='utf-8'):
                pass
        before = observations.snapshot(tmp_path)
        mode = 'wb' if deviation == 'mode' else 'w'
        kwargs = {'encoding': 'ascii' if deviation == 'encoding' else 'utf-8'}
        if deviation == 'newline':
            kwargs['newline'] = '\n'
        fd = foreign if deviation == 'foreign_descriptor' else descriptor
        with pytest.raises(observations.CaptureInvocationError):
            view.fdopen(fd, mode, **kwargs)
        assert observations.snapshot(tmp_path) == before
        assert len(host.opens) == (1 if deviation == 'repeat' else 0)
    finally:
        os.close(descriptor)
        os.close(foreign)
        Path(name).unlink()


@pytest.mark.parametrize('exists', [False, True])
@pytest.mark.parametrize('failure', [None, 'fsync', 'replace'])
def test_real_host_atomic_journal_bytes_and_failure_preservation(exists, failure, tmp_path):
    """No capture adapter: actual host text IO, fsync, replace and cleanup."""
    sandbox = tmp_path/'host'
    project = sandbox/'project'
    project.mkdir(parents=True)
    entries = [dict(id='synthetic', type='patch_file', path='res://A.txt', committed=False)]
    expected = json.dumps(entries, ensure_ascii=False, indent=1).replace('\n', os.linesep).encode('utf-8')
    case = dict(group='history', action='save', exists=exists, failure=failure, storage='user')
    original = history_operations.run_history
    with observations.references(sandbox) as (modules, _):
        storage = modules['history_manager']
        assert storage.os is os
        storage.set_storage_dir(str(sandbox/'user'))
        result = history_operations.run_history(storage, project, case)
        assert storage.os is os
    assert history_operations.run_history is original
    assert result['legacy_preserved'] and result['owned_temps_left'] == []
    assert result['unique_temp_names'] and result['before'] == (b'[]' if exists else None)
    assert [event['op'] for event in result['events']] == (['fsync'] if failure == 'fsync' else ['fsync', 'replace'])
    if failure:
        assert isinstance(result['result'], OSError)
        assert result['result'].errno == (5 if failure == 'fsync' else 13)
        assert result['preserved'] and result['after'] == result['before']
    else:
        assert result['result'] is None and result['after'] == expected
        assert not result['preserved']
    if failure != 'fsync':
        event = result['events'][1]
        assert event['temporary'] and event['same_parent']
        assert event['destination_before'] == result['before'] and event['source'] == expected


def test_real_host_journal_uses_utf8_without_capture(tmp_path):
    sandbox = tmp_path/'host'
    project = sandbox/'project'
    project.mkdir(parents=True)
    entries = [dict(id='unicode', type='patch_file', path='res://Журнал.txt',
                    note='Журнал: λ — 日本語', committed=False)]
    expected = json.dumps(entries, ensure_ascii=False, indent=1).replace('\n', os.linesep).encode('utf-8')
    with observations.references(sandbox) as (modules, _):
        storage = modules['history_manager']
        assert storage.os is os
        storage.set_storage_dir(str(sandbox/'user'))
        storage._save_journal(str(project), entries)
        journal = Path(storage._journal_path(str(project)))
        assert journal.read_bytes() == expected
        assert storage._load_journal(str(project)) == entries
        assert list(journal.parent.glob('.journal-*')) == []
