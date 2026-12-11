"""Linux executable preflight depends on its inode, never unrelated /proc access."""
import errno
import os
from types import SimpleNamespace

import pytest

from python.substrate.deployment import installation


def posix(monkeypatch, open_file):
    monkeypatch.setattr(installation, 'os', SimpleNamespace(
        name='posix', open=open_file, close=os.close,
        O_WRONLY=os.O_WRONLY, O_NOFOLLOW=getattr(os, 'O_NOFOLLOW', 0),
        O_CLOEXEC=getattr(os, 'O_CLOEXEC', 0), O_NONBLOCK=getattr(os, 'O_NONBLOCK', 0),
    ))


def test_unreadable_unrelated_proc_cannot_block_available_executable(tmp_path, monkeypatch):
    target = tmp_path / 'trusted-executable'
    target.write_bytes(b'unchanged installed bytes')
    before = target.read_bytes(), target.stat().st_mtime_ns, target.stat().st_mode
    opened, enumerated = [], []

    def inaccessible_processes(path):
        enumerated.append(str(path))
        raise PermissionError(errno.EACCES, 'Unrelated process cannot be inspected')

    def write_probe(path, flags):
        assert path == target
        assert flags & (os.O_WRONLY | os.O_RDWR) == os.O_WRONLY
        assert not flags & (os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        opened.append(path)
        return os.open(path, flags)

    monkeypatch.setattr(installation, 'Path', inaccessible_processes)
    posix(monkeypatch, write_probe)
    installation.executable_available(target)
    assert opened == [target] and enumerated == []
    assert (target.read_bytes(), target.stat().st_mtime_ns, target.stat().st_mode) == before


@pytest.mark.parametrize('code', [errno.ETXTBSY, errno.EACCES, errno.EIO])
def test_only_kernel_text_busy_is_retryable(tmp_path, monkeypatch, code):
    target = tmp_path / 'trusted-executable'
    target.write_bytes(b'unchanged installed bytes')
    failure = OSError(code, 'Kernel refused executable probe')

    def refuse(path, flags):
        raise failure

    posix(monkeypatch, refuse)
    expected = installation.InstallationBusy if code == errno.ETXTBSY else type(failure)
    with pytest.raises(expected) as caught:
        installation.executable_available(target)
    if code != errno.ETXTBSY:
        assert caught.value is failure
        assert not isinstance(caught.value, installation.InstallationBusy)
    assert target.read_bytes() == b'unchanged installed bytes'
