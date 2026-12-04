"""Unique private WAL staging under Windows delete-pending/name collisions."""
import builtins
import errno
import os
from pathlib import Path
import pytest
from python.substrate.store.modeling_store import ModelingStore


@pytest.mark.parametrize('namespace', ['modeling', 'graphics'])
def test_checkpoint_does_not_reopen_a_delete_pending_staging_name(tmp_path, monkeypatch, namespace):
    store = ModelingStore(tmp_path/'state', tmp_path/'project', namespace=namespace)
    with store.locked(): store.save('session', None, {'revision': 0})
    blocked = {store._path('session', '.intent.tmp'), store._path('session', '.json.tmp')}
    original = builtins.open
    def windows_open(path, mode='r', *args, **kwargs):
        if os.fspath(path) in blocked and 'w' in mode:
            raise PermissionError(errno.EACCES, 'simulated Windows delete-pending staging name', path)
        return original(path, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, 'open', windows_open)
    with store.locked():
        store.save('session', store.digest({'revision': 0}), {'revision': 1})
        assert store.load('session') == {'revision': 1}
    assert not Path(store._path('session', '.intent')).exists()


def test_staging_is_unique_and_fsynced_before_replace(tmp_path, monkeypatch):
    store = ModelingStore(tmp_path/'state', tmp_path/'project')
    path = store._path('session')
    old = Path(path+'.tmp'); old.parent.mkdir(parents=True); old.write_bytes(b'prior staging, not this write')
    sources, synced = [], []
    replace, fsync = os.replace, os.fsync
    def sync(fd):
        fsync(fd); synced.append(True)
    def publish(source, target):
        assert synced and Path(source).parent == Path(target).parent
        assert source != target+'.tmp'
        assert Path(source).read_bytes()
        sources.append(source); synced.clear(); replace(source, target)
    monkeypatch.setattr(os, 'fsync', sync); monkeypatch.setattr(os, 'replace', publish)
    store._atomic(path, {'revision': 1}); store._atomic(path, {'revision': 2})
    assert len(set(sources)) == 2 and store._read(path) == {'revision': 2}
    assert old.read_bytes() == b'prior staging, not this write'


def test_permanent_replace_failure_surfaces_and_cleans_only_owned_stage(tmp_path, monkeypatch):
    store = ModelingStore(tmp_path/'state', tmp_path/'project')
    path = store._path('session'); old = Path(path+'.tmp')
    old.parent.mkdir(parents=True); old.write_bytes(b'leave unchanged')
    seen = []
    def refused(source, target):
        seen.append(source)
        raise PermissionError(errno.EACCES, 'permanent target permission refusal', target)
    monkeypatch.setattr(os, 'replace', refused)
    with pytest.raises(PermissionError): store._atomic(path, {'revision': 1})
    assert len(seen) == 1 and not Path(seen[0]).exists()
    assert not Path(path).exists() and old.read_bytes() == b'leave unchanged'
