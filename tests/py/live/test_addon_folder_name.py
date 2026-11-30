"""The shipped GDScripts must compile outside the canonical addon folder."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.needs_live
PROBE = '''extends SceneTree
func _initialize() -> void:
	var paths: Array = JSON.parse_string(FileAccess.get_file_as_string("res://scripts.json"))
	var broken: Array = []
	for path in paths:
		var script = load(str(path))
		if script == null or not script.can_instantiate():
			broken.append(path)
	print("ADDON_SCRIPTS " + JSON.stringify({"total": paths.size(), "broken": broken}))
	quit(0 if broken.is_empty() else 1)
'''


@pytest.mark.parametrize('folder', ['godot_agent', 'Godot_agent-main', 'Агент с пробелами'])
def test_all_shipped_scripts_compile_with_actual_addon_folder(tmp_path, folder, monkeypatch):
    binary = (os.environ.get('GODOT_AGENT_GODOT_BIN') or os.environ.get('GODOT_BIN')
              or shutil.which('godot') or shutil.which('godot4'))
    if not binary:
        pytest.skip('Godot is required to verify addon-folder independence')
    monkeypatch.setenv('APPDATA', str(tmp_path / 'roaming'))
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    project = tmp_path / 'project'
    addon = project / 'addons' / folder
    shutil.copytree(ROOT / 'editor', addon / 'editor',
                    ignore=shutil.ignore_patterns('__pycache__', '*.uid'))
    shutil.copy2(ROOT / 'plugin.gd', addon / 'plugin.gd')
    shutil.copy2(ROOT / 'plugin.cfg', addon / 'plugin.cfg')
    (project / 'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="Addon folder probe"\n', encoding='utf-8')
    scripts = sorted('res://' + path.relative_to(project).as_posix()
                     for path in addon.rglob('*.gd'))
    (project / 'scripts.json').write_text(json.dumps(scripts), encoding='utf-8')
    (project / 'probe.gd').write_text(PROBE, encoding='utf-8')
    imported = subprocess.run(
        [binary, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    result = subprocess.run(
        [binary, '--headless', '--path', str(project), '-s', 'res://probe.gd'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    output = imported.stdout + imported.stderr + result.stdout + result.stderr
    assert imported.returncode == 0, output
    assert result.returncode == 0, output
    line = next(line for line in output.splitlines() if line.startswith('ADDON_SCRIPTS '))
    report = json.loads(line.removeprefix('ADDON_SCRIPTS '))
    assert report == {'total': len(scripts), 'broken': []}, output
    assert len(scripts) > 50
    assert 'SCRIPT ERROR' not in output and 'ERROR:' not in output, output

    try:
        harness = subprocess.run(
            [binary, '--headless', '--path', str(project), '--script',
             f'res://addons/{folder}/editor/harness/bridge_probe.gd'],
            env=dict(os.environ, HARNESS_TIMEOUT_MS='1200'), capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=45)
    except subprocess.TimeoutExpired:
        pytest.fail('renamed-addon bridge probe timed out', pytrace=False)
    # Do not expose the ephemeral bridge token in assertion diagnostics.
    safe_output = '\n'.join(line for line in (harness.stdout + harness.stderr).splitlines()
                            if not line.startswith('BRIDGE_PORT '))
    reports = [json.loads(line.removeprefix('BRIDGE_RESULT '))
               for line in safe_output.splitlines() if line.startswith('BRIDGE_RESULT ')]
    assert harness.returncode == 1 and len(reports) == 1, safe_output
    assert reports[0]['failure']['reason'] == 'no_client', safe_output
    assert reports[0]['scripts'] == {'total': len(scripts) - 1, 'broken': []}, safe_output
    assert 'SCRIPT ERROR' not in safe_output and 'ERROR:' not in safe_output, safe_output

    # Preview uses a separate engine project: it must preserve the same relative SDK layout.
    from python.substrate.engine.structural_overlay import EngineOverlay
    before = b'[gd_resource type="StandardMaterial3D" format=3 uid="uid://cyncsb"]\n\n[resource]\nroughness = 0.8\n'
    (project / 'material.tres').write_bytes(before)
    overlay = EngineOverlay(project, tmp_path / 'state', addon,
                            godot_bin=Path(binary).resolve())
    files, warnings = overlay.prepare(dict(
        action='edit_resource', resource='res://material.tres',
        operations=[dict(op='set_property', target=[], property='roughness',
                         value=dict(type='float', value=0.5))]))
    assert warnings == [] and len(files) == 1
    assert files[0]['path'] == 'res://material.tres'
    assert files[0]['before_bytes'] == before
    assert b'roughness = 0.5' in files[0]['after_bytes']
    assert b'uid="uid://cyncsb"' in files[0]['after_bytes']
    assert (project / 'material.tres').read_bytes() == before
