"""Captured Windows stream inputs must not erase native host journal coverage."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.py.engine_cache import observations
from tests.py.engine_cache import history_operations, history_stream_capture as capture
from tests.py.engine_cache.test_history_reference import test_history_corpus as check_history


STREAM_IDS = (
    'history-030-reserved-29', 'history-031-reserved-30',
    'history-032-reserved-31', 'history-035-reserved-34',
    'history-036-physical-parent-casing-rollback',
    'history-042-patch_file-metadata', 'history-043-patch_file-forget',
    'history-044-patch_file-prune', 'history-049-create_file-metadata',
    'history-050-create_file-forget', 'history-051-create_file-prune',
    'history-056-move_file-metadata', 'history-057-move_file-forget',
    'history-058-move_file-prune', 'history-063-batch-metadata',
    'history-064-batch-forget', 'history-065-batch-prune',
    'history-067-later-same-file-blocks-force', 'history-069-external-conflict-False',
)


class PosixPaths:
    def __getattr__(self, name):
        return getattr(os.path, name)

    def join(self, first, *rest):
        if first == 'snapshots':
            return '/'.join((first, *rest))
        return os.path.join(first, *rest)


class PosixStream:
    path = PosixPaths()

    def __getattr__(self, name):
        return getattr(os, name)

    def fdopen(self, fd, mode, **kwargs):
        kwargs.setdefault('newline', '\n')
        return os.fdopen(fd, mode, **kwargs)


def row_for(identity):
    return next(row for row in observations.cases('history') if row['id'] == identity)


def posix_stream(monkeypatch):
    genuine = observations.references

    @contextmanager
    def references(sandbox, native=None):
        with genuine(sandbox, native) as (modules, data_source):
            with patch.object(modules['history_manager'], 'os', PosixStream()):
                yield modules, data_source

    monkeypatch.setattr(observations, 'references', references)


@pytest.mark.parametrize('identity', STREAM_IDS)
def test_posix_stream_replays_complete_frozen_observation(identity, tmp_path, monkeypatch):
    posix_stream(monkeypatch)
    check_history(row_for(identity), tmp_path)


@pytest.mark.parametrize('identity', STREAM_IDS)
def test_unadapted_host_stream_bytes_and_snapshot_identity(identity, tmp_path):
    row = row_for(identity)
    sandbox = tmp_path/'native'
    actual = observations.observe(row['input'], sandbox)
    path = sandbox/('user/agent_history/journal.json' if row['input'].get('storage') == 'user'
                    else 'project/.agent_history/journal.json')
    raw = path.read_bytes()
    journal = json.loads(raw)
    assert raw == json.dumps(journal, ensure_ascii=False, indent=1).replace('\n', os.linesep).encode('utf-8')
    for entry in journal:
        for item in [entry, *entry.get('files', [])]:
            if item.get('snapshot'):
                name = item['snapshot'].split(os.sep)
                assert len(name) == 2 and name[0] == 'snapshots'
                if not row['input'].get('missing_snapshot'):
                    assert (path.parent/item['snapshot']).samefile(path.parent/'snapshots'/name[1])
    assert not list(path.parent.glob('.journal-*'))
    assert actual['before']['files']['project/A.txt'] == row['expected']['before']['files']['project/A.txt']


@pytest.mark.parametrize('damage', ['journal_bytes', 'snapshot_bytes', 'result', 'file_bytes'])
def test_complete_assertion_still_rejects_payload_damage(damage, tmp_path, monkeypatch):
    original = observations.observe

    def damaged(*args):
        actual = deepcopy(original(*args))
        if damage == 'journal_bytes':
            actual['after']['files']['user/agent_history/journal.json']['bytes'] += 1
        elif damage == 'snapshot_bytes':
            actual['after']['files']['user/agent_history/snapshots/000000000001_before']['sha256'] = '0'*64
        elif damage == 'result':
            actual['result']['metadata']['id'] = 'foreign'
        else:
            actual['result']['files']['A.txt']['base64'] = ''
        return actual

    monkeypatch.setattr('tests.py.engine_cache.test_history_reference.observe', damaged)
    with pytest.raises(AssertionError):
        check_history(row_for('history-042-patch_file-metadata'), tmp_path)


def test_stream_registry_is_exact():
    assert set(capture.STREAM_INPUTS) == set(STREAM_IDS)


@pytest.mark.parametrize('identity', STREAM_IDS)
@pytest.mark.parametrize('damage', ['input', 'typed_input', 'expected'])
def test_stream_capture_rejects_changed_pinned_record(identity, damage, tmp_path):
    row = deepcopy(row_for(identity))
    if damage == 'input':
        row['input']['extra'] = True
    elif damage == 'typed_input':
        row['input']['group'] = 1
    else:
        row['expected']['after']['files'] = {}
    with pytest.raises(ValueError), capture.captured_history_stream(row, tmp_path/'owned'):
        pytest.fail('changed record accepted')
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('location', ['repository', 'parent', 'existing'])
def test_stream_capture_requires_fresh_external_sandbox(location, tmp_path):
    sandbox = {'repository': observations.ROOT, 'parent': observations.ROOT.parent,
               'existing': tmp_path}[location]
    with pytest.raises(ValueError), capture.captured_history_stream(row_for(STREAM_IDS[0]), sandbox):
        pytest.fail('foreign sandbox accepted')


@pytest.mark.parametrize('deviation', ['missing', 'input', 'project', 'repeat', 'no_writes'])
def test_stream_capture_requires_exact_driver_and_write_shape(deviation, tmp_path, monkeypatch):
    row, sandbox = row_for('history-042-patch_file-metadata'), tmp_path/'owned'
    original = history_operations.run_history
    if deviation == 'no_writes':
        monkeypatch.setattr(history_operations, 'run_history', lambda *args: None)
    with pytest.raises(observations.CaptureInvocationError):
        with capture.captured_history_stream(row, sandbox):
            if deviation == 'missing':
                pass
            elif deviation in ('repeat', 'no_writes'):
                observations.observe(row['input'], sandbox)
                if deviation == 'repeat':
                    history_operations.run_history(None, sandbox/'project', row['input'])
            else:
                data = {**row['input'], 'kind': 'unknown'} if deviation == 'input' else row['input']
                project = sandbox/('other' if deviation == 'project' else 'project')
                history_operations.run_history(None, project, data)
    if deviation != 'no_writes':
        assert history_operations.run_history is original


@pytest.mark.parametrize('arguments', [
    ('snapshots', 'foreign'), ('snapshots', 'known', 'extra'),
    ('foreign', 'snapshots\\known'), ('parent', 'snapshots\\foreign'),
    ('parent', 'snapshots\\known', 'extra'),
])
def test_snapshot_port_refuses_unknown_names_and_io_roots(arguments):
    view = capture._SnapshotPaths(os.path, Path('parent'), frozenset({'known'}))
    with pytest.raises(observations.CaptureInvocationError):
        view.join(*arguments)
    assert view.created == set()


def test_snapshot_port_translates_only_declared_physical_io(tmp_path):
    view = capture._SnapshotPaths(os.path, tmp_path, frozenset({'known'}))
    assert view.join('snapshots', 'known') == 'snapshots\\known'
    assert view.join(str(tmp_path), 'snapshots\\known') == os.path.join(str(tmp_path), 'snapshots', 'known')
    assert view.join(str(tmp_path), 'ordinary', 'file') == os.path.join(str(tmp_path), 'ordinary', 'file')
    assert view.created == {'known'}
