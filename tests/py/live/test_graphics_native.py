"""Actual Godot UI/input/GPU primitives, isolated from provider and project publication."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import pytest
from python.modules.graphics.editor.domain.document import new_document
from python.modules.graphics.editor.domain.generators import descriptors
from tests.py.live.editor_probe import enable_probe

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_graphics_native_drawing_layout_and_gpu_bake(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot: pytest.skip('actual Godot GPU required, not acceptance')
    project = tmp_path/'project'; addon = project/'addons/godot_agent'; addon.mkdir(parents=True)
    shutil.copytree(ROOT/'editor', addon/'editor', ignore=shutil.ignore_patterns('*.uid', '__pycache__'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Graphics native acceptance"\n', encoding='utf-8')
    shutil.copyfile(ROOT/'tests/godot/graphics/native.gd', project/'probe.gd')
    (project/'capture.json').write_text(json.dumps(dict(directory=str(tmp_path), document=new_document('fixture', 'Пиксельный герой', 32, 32),
        generators=descriptors())), encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=90)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    enable_probe(project)
    result = subprocess.run([godot, '--editor', '--rendering-method', 'gl_compatibility', '--path', str(project)],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=80)
    output = result.stdout+result.stderr; (tmp_path/'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'GRAPHICS_NATIVE_OK' in output, output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
    assert 'Parameter "current_window" is null' not in output, output
    data = json.loads((tmp_path/'graphics.json').read_text('utf-8'))
    assert data['gesture'] and data['gpu'] and len(data['sizes']) == 3
    for image in ('graphics-wide.png', 'graphics-narrow.png'): assert (tmp_path/image).stat().st_size > 1000
