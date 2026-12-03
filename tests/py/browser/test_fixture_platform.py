"""The fake Windows browser IO must be explicit and local on every native host."""
import importlib
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace

import pytest


def test_fixture_leaves_real_socket_and_process_modules_untouched(b1_browser_env):
    originals = (socket.socket, socket.create_connection, subprocess.Popen)
    env = b1_browser_env()
    assert env.module.socket is not socket
    assert env.module.subprocess is not subprocess
    assert (socket.socket, socket.create_connection, subprocess.Popen) == originals
    with env.module.ReadOnlyBrowser('inert-chrome', 'inert-driver'):
        assert env.launch_kwargs['close_fds'] is True
    assert (socket.socket, socket.create_connection, subprocess.Popen) == originals


@pytest.mark.parametrize('missing', ['socket', 'subprocess', 'both'])
def test_fixture_models_windows_io_without_windows_host_metadata(b1_browser_env, monkeypatch, missing):
    facade = importlib.import_module('python.substrate.llm.browser.facade')
    if missing in ('socket', 'both'):
        monkeypatch.setattr(facade, 'socket', SimpleNamespace(
            SOL_SOCKET=1, socket=socket.socket, create_connection=socket.create_connection))
    if missing in ('subprocess', 'both'):
        monkeypatch.setattr(facade, 'subprocess', SimpleNamespace(
            Popen=subprocess.Popen, TimeoutExpired=subprocess.TimeoutExpired))
    env = b1_browser_env()
    with env.module.ReadOnlyBrowser('inert-chrome', 'inert-driver'):
        assert ('probe.option', (65535, -5, 1)) in env.calls
        startup = env.launch_kwargs['startupinfo']
        assert startup.dwFlags == 1 and startup.wShowWindow == 7
        assert env.calls.index(('probe.close',)) < env.calls.index(('Popen',))


def test_linux_push_keeps_browser_model_and_runtime_assertions_selected():
    root = Path(__file__).resolve().parents[3]
    quick = (root / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    for path in ('tests/py/browser/test_fixture_platform.py',
                 'tests/py/browser/test_browser_runtime_owner.py',
                 'tests/py/unit/test_browser_b1_facade.py',
                 'tests/py/security/test_browser_b1_guards.py'):
        assert '--test ' + path in quick
