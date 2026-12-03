"""Project lease ownership, legacy compatibility and abrupt-death regressions."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest
from python.substrate.store.lock import FileLock


def test_foreign_release_cannot_remove_live_owner(tmp_path):
    owner=FileLock(tmp_path)
    other=FileLock(tmp_path)
    assert owner.acquire()
    try:
        before=Path(owner.path).read_bytes()
        other.release()
        assert Path(owner.path).read_bytes()==before
        assert not other.acquire()
    finally:
        owner.release()
        other.release()


def test_live_kernel_lease_survives_diagnostic_marker_removal(tmp_path):
    owner,other=FileLock(tmp_path),FileLock(tmp_path)
    assert owner.acquire()
    try:
        Path(owner.path).unlink()
        assert not other.acquire()
    finally:
        owner.release()
        other.release()
    assert other.acquire()
    other.release()


@pytest.mark.parametrize('raw',[b'{}',b'{"pid":99999999,"at":0}',b'broken',
    b'{"version":999,"protocol":"future"}',b'\xff'])
def test_unknown_or_legacy_marker_is_never_stolen_by_pid_or_age(tmp_path,raw):
    lock=FileLock(tmp_path)
    Path(lock.path).write_bytes(raw)
    assert not lock.acquire()
    lock.release()
    assert Path(lock.path).read_bytes()==raw


def test_abrupt_exit_releases_lease_without_pid_based_marker_deletion(tmp_path):
    root=Path(__file__).resolve().parents[3]
    code=('import os,sys; from python.substrate.store.lock import FileLock; '
          'lock=FileLock(sys.argv[1]); assert lock.acquire(); '
          'print("LOCKED",flush=True); os._exit(77)')
    result=subprocess.run([sys.executable,'-c',code,str(tmp_path)],cwd=root,
        env=dict(os.environ,PYTHONPATH=str(root)),capture_output=True,text=True,timeout=20)
    assert result.returncode==77 and result.stdout.strip()=='LOCKED',result.stderr
    lock=FileLock(tmp_path)
    before=json.loads(Path(lock.path).read_text('utf-8'))
    assert lock.acquire(),'a dead new-protocol owner stranded recovery'
    try:
        after=json.loads(Path(lock.path).read_text('utf-8'))
        assert after['lease_id']!=before['lease_id']
        assert not FileLock(tmp_path).acquire()
    finally:
        lock.release()
    assert not Path(lock.path).exists()


def test_same_instance_is_not_reentrant_and_release_is_idempotent(tmp_path):
    lock=FileLock(tmp_path)
    assert lock.acquire()
    try:
        assert not lock.acquire()
    finally:
        lock.release()
    lock.release()
    with lock:
        assert lock.held()


def test_replaced_marker_is_not_deleted_by_previous_owner(tmp_path):
    lock=FileLock(tmp_path)
    assert lock.acquire()
    replacement=b'{"foreign":"not owned by this lease"}'
    Path(lock.path).write_bytes(replacement)
    lock.release()
    assert Path(lock.path).read_bytes()==replacement
    assert not FileLock(tmp_path).acquire()


def test_array_shaped_protocol_claim_is_not_a_marker(tmp_path):
    lock=FileLock(tmp_path)
    raw=json.dumps(list(dict(version=2,protocol='os-lease-v1',lease_id='0'*32,pid=1,at=0).items())).encode()
    Path(lock.path).write_bytes(raw)
    assert not lock.acquire()
    lock.release()
    assert Path(lock.path).read_bytes()==raw
