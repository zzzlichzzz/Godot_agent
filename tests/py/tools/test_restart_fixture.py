"""The restart probe must supply the platform launcher without running an updater."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.py.live import test_active_chat_restart as fixture


@pytest.mark.parametrize('platform', ['nt', 'posix'])
def test_restart_fixture_installs_platform_entrypoint(tmp_path, monkeypatch, platform):
    modes = []
    original = Path.chmod
    def chmod(path, mode):
        modes.append((path, mode))
        original(path, mode)
    monkeypatch.setattr(Path, 'chmod', chmod)
    fixture.install_restart_server(tmp_path, platform=platform)
    assert (tmp_path/'main.py').read_bytes() == fixture.SERVER.encode('utf-8')
    bundled = tmp_path/'addons/godot_agent/python/dist/godot_agent_server'
    if platform == 'posix':
        assert bundled.read_bytes() == b'#!/usr/bin/env python3\n' + fixture.SERVER.encode('utf-8')
        assert modes == [(bundled, 0o755)]
        if os.name == 'posix':
            assert bundled.stat().st_mode & 0o111
    else:
        assert not bundled.exists()
        assert modes == []


def test_restart_fixture_updater_cannot_start_a_listener(tmp_path):
    script = tmp_path/'main.py'
    script.write_text(fixture.SERVER, encoding='utf-8')
    run = subprocess.run(
        [sys.executable, str(script), '--agent-update', 'reconcile', '--addon', str(tmp_path)],
        env=dict(os.environ, RESTART_FIXTURE=str(tmp_path)),
        capture_output=True, timeout=3,
    )
    assert run.returncode == 64, (run.stdout, run.stderr)
    assert not (tmp_path/'port').exists()
    assert not (tmp_path/'requests.jsonl').exists()
