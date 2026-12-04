"""Production modeling controls fit their area, including a populated inspector."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_modeling_layout_with_long_names_and_narrow_workspace(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('actual Godot required; a skip is not layout acceptance')
    project = tmp_path / 'project'
    addon = project / 'addons/godot_agent'
    addon.mkdir(parents=True)
    shutil.copytree(ROOT / 'editor', addon / 'editor',
                    ignore=shutil.ignore_patterns('*.uid', '__pycache__'))
    (project / 'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Modeling layout regression"\n',
        encoding='utf-8')
    shutil.copyfile(ROOT / 'tests/godot/modeling/layout.gd', project / 'probe.gd')
    (project / 'capture.json').write_text(json.dumps({
        'directory': str(tmp_path), 'evidence': str(tmp_path / 'layout.json'),
    }), encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path / 'roaming'),
               LOCALAPPDATA=str(tmp_path / 'local'))
    imported = subprocess.run(
        [godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        env=env, timeout=90)
    assert imported.returncode == 0, imported.stdout + imported.stderr
    result = subprocess.run(
        [godot, '--editor', '--rendering-method', 'gl_compatibility',
         '--path', str(project), '--script', 'probe.gd'],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        env=env, timeout=75)
    output = result.stdout + result.stderr
    (tmp_path / 'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'MODELING_LAYOUT_OK' in output, output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
    evidence = json.loads((tmp_path / 'layout.json').read_text('utf-8'))
    assert len(evidence['sizes']) == 4
    assert evidence['single_apply'] and evidence['locked'] and evidence['empty']
    assert (tmp_path / 'layout-wide.png').stat().st_size > 1000
    assert (tmp_path / 'layout-narrow.png').stat().st_size > 1000
