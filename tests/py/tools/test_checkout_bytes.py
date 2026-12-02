"""A native checkout must not rewrite pinned sources or corpus input bytes."""
import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('autocrlf', ['true', 'input', 'false'])
def test_checkout_preserves_captured_bytes_under_user_git_defaults(tmp_path, autocrlf):
    source = tmp_path / 'source'
    source.mkdir()
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)

    def git(*args):
        return subprocess.run(['git', '-c', 'core.hooksPath=' + str(tmp_path / 'no-hooks'),
                               *args], cwd=source, env=env, check=True,
                              capture_output=True)

    git('init', '--quiet')
    captured = {
        'editor/native/agent_navigation_link.gd':
            (ROOT / 'editor/native/agent_navigation_link.gd').read_bytes(),
        'editor/native/agent_start_screen.gd':
            (ROOT / 'editor/native/agent_start_screen.gd').read_bytes(),
        'tools/security_audit.py': (ROOT / 'tools/security_audit.py').read_bytes(),
        'fixtures/corpus/lf.gd': b'extends Node\n# pinned LF\n',
        'fixtures/corpus/crlf.py': b'# pinned CRLF\r\nvalue = 1\r\n',
        'fixtures/corpus/mixed.tscn': b'[gd_scene]\r\n[node name="X"]\n',
        'fixtures/corpus/non-text.dat': b'\x00\xff\n\r\n',
        'python/dist/godot_agent_server.exe': b'MZ\x00\r\n\n',
    }
    (source / '.gitattributes').write_bytes((ROOT / '.gitattributes').read_bytes())
    for name, raw in captured.items():
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    git('-c', 'core.autocrlf=false', 'add', '.')
    exported = tmp_path / 'exported'
    git('-c', 'core.autocrlf=' + autocrlf, 'checkout-index', '--all',
        '--prefix=' + exported.as_posix() + '/')
    assert {name: (exported / name).read_bytes() for name in captured} == captured
