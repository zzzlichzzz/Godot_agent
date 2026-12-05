"""Bounded cross-process serialization without deleting or stealing an active lease."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import time
import pytest
from python.kernel.errors import AppError
from python.substrate.store import modeling_store
from python.substrate.store.modeling_store import ModelingStore
from python.substrate.store.workspace_lock import WorkspaceLock


@contextmanager
def held_by_process(tmp_path, namespace, *, update=False):
    ready = tmp_path/'owner-ready'
    code = '''
from pathlib import Path
import sys
from python.substrate.store.modeling_store import ModelingStore
s = ModelingStore(sys.argv[1], sys.argv[2], namespace=sys.argv[3])
with s.locked():
    Path(sys.argv[4]).write_text('held', encoding='ascii')
    assert sys.stdin.readline().strip() == 'release'
    if sys.argv[5] == 'update':
        before = s.load('session')
        s.save('session', s.digest(before), {'revision': before['revision'] + 1})
'''
    owner = subprocess.Popen([sys.executable, '-c', code, str(tmp_path/'state'),
        str(tmp_path/'project'), namespace, str(ready), 'update' if update else 'hold'],
        cwd=Path(__file__).parents[3], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    sent = False
    def release():
        nonlocal sent
        if not sent:
            owner.stdin.write('release\n'); owner.stdin.flush(); sent = True
    try:
        deadline = time.monotonic() + 15
        while not ready.exists():
            assert owner.poll() is None, owner.communicate()
            assert time.monotonic() < deadline, 'Lock owner did not become ready'
            time.sleep(.01)
        yield owner, release
    finally:
        if owner.poll() is None:
            release()
        try:
            stdout, stderr = owner.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            owner.kill(); owner.communicate(); raise
        assert owner.returncode == 0, (stdout, stderr)


@pytest.mark.parametrize('namespace', ['modeling', 'graphics'])
def test_brief_contention_waits_and_reads_the_committed_checkpoint(tmp_path, monkeypatch, namespace):
    store = ModelingStore(tmp_path/'state', tmp_path/'project', namespace=namespace)
    with store.locked(): store.save('session', None, {'revision': 0})
    with held_by_process(tmp_path, namespace, update=True) as (_, release):
        original = store._file_lock.acquire
        attempts = []
        def acquire():
            acquired = original(); attempts.append(acquired)
            if not acquired: release()
            return acquired
        monkeypatch.setattr(store._file_lock, 'acquire', acquire)
        with store.locked():
            assert store.load('session') == {'revision': 1}
        assert attempts[0] is False and attempts[-1] is True
    assert Path(store._file_lock.path).read_bytes() == b'0'


@pytest.mark.parametrize('namespace', ['modeling', 'graphics'])
def test_long_contention_is_bounded_and_never_enters_or_steals(tmp_path, monkeypatch, namespace):
    store = ModelingStore(tmp_path/'state', tmp_path/'project', namespace=namespace)
    with store.locked(): store.save('session', None, {'revision': 0})
    checkpoint = Path(store._path('session')); before = checkpoint.read_bytes()
    monkeypatch.setattr(modeling_store, 'LOCK_WAIT_SECONDS', .08, raising=False)
    entered = []
    with held_by_process(tmp_path, namespace) as (owner, _):
        started = time.monotonic()
        with pytest.raises(AppError):
            with store.locked(): entered.append(True)
        elapsed = time.monotonic() - started
        assert .07 <= elapsed < 1
        assert not entered and owner.poll() is None
        contender = WorkspaceLock(store.root)
        acquired = contender.acquire()
        try: assert acquired is False, 'Active owner must retain its lease'
        finally:
            if acquired: contender.release()
        assert checkpoint.read_bytes() == before
    assert Path(store._file_lock.path).read_bytes() == b'0'
    with store.locked(): assert store.load('session') == {'revision': 0}


def test_nested_failure_keeps_the_outer_lease(tmp_path, monkeypatch):
    store = ModelingStore(tmp_path/'state', tmp_path/'project')
    monkeypatch.setattr(modeling_store, 'LOCK_WAIT_SECONDS', .02, raising=False)
    with store.locked():
        with pytest.raises(AppError):
            with store.locked(): pytest.fail('Nested lease must not be granted')
        contender = WorkspaceLock(store.root)
        acquired = contender.acquire()
        try: assert acquired is False
        finally:
            if acquired: contender.release()
    with store.locked(): assert store.ids() == []
