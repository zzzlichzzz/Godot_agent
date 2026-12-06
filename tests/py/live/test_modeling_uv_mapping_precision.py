"""Real isolated UV widgets; no editor session, server, provider or bundled EXE."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ('editor/native/modeling/inspector.gd', 'editor/native/modeling/ui.gd',
           'editor/native/agent_theme.gd')
SCENARIOS = ('rotation', 'mirror_u', 'mirror_v', 'combined', 'tile_edit_u',
             'tile_edit_v', 'tile_edit_both', 'face_switch', 'arrows', 'blur_commit',
             'near_boundary_edit', 'reset', 'identity', 'range', 'enter_unchanged')


@pytest.mark.needs_live
@pytest.mark.parametrize('scenario', SCENARIOS)
def test_native_uv_tile_precision_survives_unrelated_controls_and_real_edits(tmp_path, scenario):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires explicit real Godot; skip is not acceptance')
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    before = {path: sha256((ROOT/path).read_bytes()).hexdigest() for path in SCRIPTS}
    for path in SCRIPTS:
        target = project/path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/path, target)
    shutil.copyfile(ROOT/'tests/godot/modeling/uv_mapping_precision.gd', project/'probe.gd')
    rng = random.Random(124)
    pairs = [(.015, 1/3), (.0171234567890123, 12345.678901234567),
             (17.123456789, math.nextafter(.01, math.inf)),
             (.01, 1_000_000), (math.nextafter(.01, math.inf), math.nextafter(1_000_000, 0))]
    pairs.extend((10**rng.uniform(-2, 6), 10**rng.uniform(-2, 6)) for _ in range(64))
    # Raw doubles keep the widget oracle independent of Godot's JSON/decimal formatting.
    (project/'samples.bin').write_bytes(b''.join(struct.pack('<dd', *pair) for pair in pairs))
    env = dict(os.environ)
    for key in ('APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP'):
        folder = tmp_path/'runtime'/key
        folder.mkdir(parents=True, exist_ok=True)
        env[key] = str(folder)
    command = [godot, '--headless', '--path', str(project), '--script', 'res://probe.gd',
               '--', scenario]
    result = subprocess.run(command, cwd=project, env=env, capture_output=True, timeout=40)
    log = result.stdout+result.stderr
    (tmp_path/'godot.log').write_bytes(log)
    (tmp_path/'command.json').write_text(json.dumps(dict(command=command,
        returncode=result.returncode, source_sha256=before), indent=2), encoding='utf-8')
    assert result.returncode == 0, log.decode('utf-8', errors='replace')
    assert f'MODELING_UV_PRECISION_OK:{scenario}'.encode() in log, log
    assert b'SCRIPT ERROR' not in log and b'ERROR:' not in log, log
    assert before == {path: sha256((ROOT/path).read_bytes()).hexdigest() for path in SCRIPTS}
    assert before == {path: sha256((project/path).read_bytes()).hexdigest() for path in SCRIPTS}
