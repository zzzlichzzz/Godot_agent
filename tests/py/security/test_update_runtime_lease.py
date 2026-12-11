"""Runtime leases exclude installation before WAL and are installation-scoped."""
import subprocess
import sys
import os
import shutil
from pathlib import Path

import pytest

from python.modules.deployment.updates import app
from tests.py.security.test_addon_update_store import deployment, prepared, tree


def test_readers_coexist_but_block_apply_before_intent(deployment):
    from python.substrate.deployment.installation import lease

    addon, store, digest = prepared(deployment)
    before = tree(addon)
    with lease(addon), lease(addon):
        with pytest.raises(BlockingIOError):
            app.apply(store, digest, True)
        assert tree(addon) == before and store.load('journal.json') is None
    assert app.apply(store, digest, True)['ok']
    with lease(addon):
        with pytest.raises(BlockingIOError):
            app.rollback(store, digest, True)
    assert app.rollback(store, digest, True)['ok'] and tree(addon) == before


def test_exclusive_blocks_new_runtime_not_other_installations(deployment, tmp_path):
    from python.substrate.deployment.installation import lease

    addon, store, _ = deployment
    with store.lock(), lease(tmp_path / 'other-installation'):
        with pytest.raises(BlockingIOError):
            with lease(addon):
                pytest.fail('runtime admitted during installation')


def test_kernel_releases_lease_after_child_crash(deployment):
    addon, store, _ = deployment
    code = ('import sys; from python.substrate.deployment.installation import lease; '
            'ctx=lease(sys.argv[1]); ctx.__enter__(); print("ready",flush=True); sys.stdin.read()')
    child = subprocess.Popen([sys.executable, '-B', '-c', code, str(addon)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == 'ready'
        with pytest.raises(BlockingIOError):
            with store.lock():
                pytest.fail('live child ignored')
        child.kill()
        child.wait(timeout=10)
        with store.lock():
            pass
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=10)


@pytest.mark.parametrize('busy', ['handle', 'image'] if os.name == 'nt' else ['image'])
def test_old_busy_executable_refuses_before_journal_or_first_write(deployment, busy):
    addon, _, _ = deployment
    installed = addon / 'python/dist/godot_agent_server.exe'
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b'MZold')
    if busy == 'handle':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(installed), 0x80000000, 3, None, 3, 0x80, None)
        assert handle != ctypes.c_void_p(-1).value
        close = lambda: kernel.CloseHandle(handle)
    elif os.name == 'nt':
        # A mapped image can permit DELETE access but still cannot be replaced.
        # Only execute a copied trusted Windows binary; stdin closes it normally.
        shutil.copy2(Path(os.environ['SystemRoot']) / 'System32/cmd.exe', installed)
        child = subprocess.Popen([str(installed), '/d', '/q'], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert child.poll() is None, child.communicate(timeout=10)
        close = lambda: child.communicate(b'exit\n', timeout=10)
    else:
        # A copied trusted system ELF avoids Python-home/library relocation.
        # Keep it alive on owned stdin, then close normally with EOF.
        shutil.copy2('/bin/cat', installed)
        installed.chmod(0o700)
        child = subprocess.Popen([str(installed)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child.stdin.write(b'ready\n')
        child.stdin.flush()
        assert child.stdout.readline().strip() == b'ready'
        close = lambda: child.communicate(timeout=10)
    try:
        _, store, digest = prepared(deployment)
        before = tree(addon)
        with pytest.raises(BlockingIOError):
            app.apply(store, digest, True)
        assert tree(addon) == before and store.load('journal.json') is None
    finally:
        close()
    assert app.apply(store, digest, True)['ok']
    assert app.rollback(store, digest, True)['ok'] and tree(addon) == before
