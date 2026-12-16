"""Native acceptance must observe server exit and the real kernel lease, not a launcher."""
import subprocess
import sys

import pytest

from tests.py.live.test_installed_server_start import _wait_for_shutdown


def test_endpoint_must_also_be_removed_after_exit(tmp_path):
    addon = tmp_path / 'addon'
    addon.mkdir()
    endpoint = tmp_path / 'http_endpoint.json'
    endpoint.write_text('{}\n', encoding='utf-8')
    child = subprocess.Popen([sys.executable, '-B', '-c', 'pass'])
    assert child.wait(timeout=10) == 0
    with pytest.raises(AssertionError, match="'endpoint_present': True") as error:
        _wait_for_shutdown(addon, endpoint, child.pid, timeout=.1)
    assert "'process_exited': True" in str(error.value) and "'lease_busy': False" in str(error.value)
    endpoint.unlink()
    assert _wait_for_shutdown(addon, endpoint, child.pid, timeout=1)['process_exited']


@pytest.mark.parametrize('server_exited', [False, True], ids=['server-still-live', 'cleanup-lease-still-held'])
def test_missing_endpoint_is_not_shutdown_evidence(tmp_path, server_exited):
    addon = tmp_path / 'addon'
    addon.mkdir()
    endpoint = tmp_path / 'http_endpoint.json'
    code = ('import os,sys; from python.substrate.deployment.installation import lease; '
            'ctx=lease(sys.argv[1]); ctx.__enter__(); print(os.getpid(),flush=True); sys.stdin.read()')
    child = subprocess.Popen([sys.executable, '-B', '-c', code, str(addon)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        pid = int(child.stdout.readline().strip())
        if server_exited:
            exited = subprocess.Popen([sys.executable, '-B', '-c', 'pass'])
            assert exited.wait(timeout=10) == 0
            pid = exited.pid
        assert not endpoint.exists()
        with pytest.raises(AssertionError, match="'lease_busy': True") as error:
            _wait_for_shutdown(addon, endpoint, pid, timeout=.1)
        assert f"'process_exited': {server_exited}" in str(error.value)
    finally:
        child.communicate(timeout=10)
    assert child.returncode == 0
    stopped = _wait_for_shutdown(addon, endpoint, pid, timeout=1)
    assert stopped['process_exited'] and not stopped['endpoint_present'] and not stopped['lease_busy']
