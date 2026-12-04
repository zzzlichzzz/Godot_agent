"""Exercise the delivered chest and keyboard controls in real Godot/OpenGL."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_delivered_chest_opens_at_its_hinge_with_lossless_textures(tmp_path):
    example = Path(os.environ.get('GODOT_AGENT_CHEST_EXAMPLE_DIR') or ROOT/'examples/modeling/chest')
    if not example.is_dir():
        pytest.fail('Local chest assets are not distributed with source. Set '
            'GODOT_AGENT_CHEST_EXAMPLE_DIR to the chest directory; missing assets '
            'are not acceptance.', pytrace=False)
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('Actual Godot/OpenGL required; not acceptance')
    project = tmp_path/'project'
    target = project/'addons/godot_agent/examples/modeling/chest'
    shutil.copytree(example, target,
        ignore=shutil.ignore_patterns('*.uid'))
    shutil.copyfile(ROOT/'tests/godot/modeling/chest_example.gd', project/'verify.gd')
    (project/'project.godot').write_text('config_version=5\n[application]\n'
        'config/name="Delivered MCP chest acceptance"\n[rendering]\n'
        'renderer/rendering_method="gl_compatibility"\n', encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=90)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    result = subprocess.run([godot, '--path', str(project), '--rendering-method', 'gl_compatibility',
        '--script', 'res://verify.gd', '--quit-after', '200'], capture_output=True,
        text=True, encoding='utf-8', errors='replace', env=env, timeout=50)
    output = imported.stdout+imported.stderr+result.stdout+result.stderr
    (tmp_path/'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'CHEST_EXAMPLE_OK' in output, output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
    assert (project/'open.png').is_file() and (project/'closed.png').is_file()
