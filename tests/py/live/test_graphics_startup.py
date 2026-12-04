"""Real editor startup after a derived Graphics script failed against a stale base."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from tests.py.live.editor_probe import enable_probe

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
@pytest.mark.parametrize('scenario', ['normal', 'stale_client', 'invalid_client'])
def test_workbench_startup_with_cached_graphics_dependency(tmp_path, scenario):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('Actual Godot editor required; not acceptance')
    project = tmp_path/'project'
    addon = project/'addons/godot_agent'
    addon.mkdir(parents=True)
    shutil.copytree(ROOT/'editor', addon/'editor', ignore=shutil.ignore_patterns('*.uid', '__pycache__'))
    (project/'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Graphics startup regression"\n', encoding='utf-8')
    (project/'startup.json').write_text(json.dumps(dict(scenario=scenario)), encoding='utf-8')
    shutil.copyfile(ROOT/'tests/godot/graphics/startup.gd', project/'probe.gd')
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=90)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    enable_probe(project)
    result = subprocess.run([godot, '--headless', '--editor', '--path', str(project)],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=40)
    output = result.stdout+result.stderr
    (tmp_path/'godot.log').write_text(output, encoding='utf-8')
    marker = 'GRAPHICS_STARTUP_DEGRADED_OK' if scenario == 'invalid_client' else 'GRAPHICS_STARTUP_OK'
    assert result.returncode == 0 and marker in output, output
    # Godot streams stdout and stderr separately. Ignore only the deliberately induced parser error.
    if scenario == 'stale_client':
        assert 'Fixture did not invalidate' not in output, output
        assert 'Identifier not found: project_header_name' in output, output
    script_errors = re.findall(r'^SCRIPT ERROR: (.+)$', output, re.MULTILINE)
    expected_errors = {'normal': [], 'stale_client': ['Compile Error: Identifier not found: project_header_name'],
                       'invalid_client': ['Parse Error: Expected parameter name.']*2}
    assert script_errors == expected_errors[scenario], output
    for error in ('Invalid call.', 'Invalid access to property', 'Workspace initialization did not complete'):
        assert error not in output, output
    if scenario == 'normal':
        assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
