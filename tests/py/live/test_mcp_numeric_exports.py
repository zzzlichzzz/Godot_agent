"""Real scene preview, dependency guards and rollback with inert numeric exports."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from python.formats.gdscript.overlay_interface import project_interface
from tests.py.live.test_mcp_feedback import call, mcp, ok, physical

pytestmark = pytest.mark.needs_live
CASES = json.loads((Path(__file__).resolve().parents[3] /
                    'fixtures/corpus/assistant/write/cases/numeric_exports.json').read_bytes())


def test_godot_reads_identical_numeric_defaults(tmp_path):
    # Only these synthetic declarations are loaded. Compare binary values in Godot:
    # JSON and the editor both print the differing floats as 0.46.
    raw = b'''extends Node
const HEIGHT := 1.46
const STEP := 0.1
@export var clearance := HEIGHT + 0.02
@export var difference := HEIGHT - 1
@export var total := STEP + 0.2
@export_flags_3d_physics var mask := 0xFFFFFFFF
'''
    (tmp_path / 'project.godot').write_bytes(b'config_version=5\n')
    (tmp_path / 'original.gd').write_bytes(raw)
    (tmp_path / 'stub.gd').write_bytes(project_interface(raw).render({'Node': {}}, {}, {}))
    probe = tmp_path / 'compare.gd'
    probe.write_bytes(b'''extends SceneTree
func _initialize():
    var a = load("res://original.gd").new()
    var b = load("res://stub.gd").new()
    var matches = true
    for field in ["clearance", "difference", "total", "mask"]:
        if var_to_bytes(a.get(field)) != var_to_bytes(b.get(field)):
            print("MISMATCH:", field)
            matches = false
    a.free()
    b.free()
    print("IDENTICAL:", matches)
    quit()
''')
    result = subprocess.run([os.environ['GODOT_AGENT_GODOT_BIN'], '--headless', '--path', str(tmp_path),
                             '--script', str(probe)], capture_output=True, timeout=60)
    log = (result.stdout + result.stderr).decode('utf-8', 'replace')
    assert result.returncode == 0 and 'ERROR:' not in log and 'IDENTICAL:true' in log, log


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_numeric_exports_in_scene_dependency(mcp):
    client, project = mcp
    script = project / 'controller.gd'
    script.write_bytes(('extends Node3D\n' + '\n'.join(case['source'] for case in CASES.values()) +
                        '\nstatic var probe = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n').encode())
    scene = project / 'level.tscn'
    scene.write_bytes(b'[gd_scene format=3]\n\n[ext_resource type="Script" path="res://controller.gd" id="1"]\n\n'
                      b'[node name="Level" type="Node3D"]\n\n[node name="Player" type="Node3D" parent="."]\n'
                      b'script = ExtResource("1")\nmask = 0\nclearance = 0.0\n')
    before = physical(project)
    command = dict(type='create_scene_component', scene='res://level.tscn', parent='.', name='Ramp', node_type='CSGBox3D')
    wrong = call(client, 'assistant_plan', action=dict(action='plan', command=command))
    assert wrong['kind'] == 'invalid_input' and 'plan.steps' in wrong['message']
    assert 'project_command' in wrong['hint'] and physical(project) == before
    action = dict(action='project_command', command=command)
    preview = ok(client, 'assistant_plan', action=action)
    assert preview['state'] == 'PREPARED' and physical(project) == before
    script.write_bytes(before['controller.gd'].replace(b'1.46', b'1.36'))
    changed = physical(project)
    stale = call(client, 'assistant_confirm', plan_id=preview['plan_id'], digest=preview['digest'], approved=True)
    assert stale['kind'] == 'stale_plan' and physical(project) == changed
    script.write_bytes(before['controller.gd'])
    edit = dict(action='edit_scene', scene=command['scene'], operations=[
        dict(op='add_node', parent='.', name='Ramp', type='CSGBox3D')])
    for extra in (dict(description='Add ramp'), dict(checks=[])):
        wrong = call(client, 'assistant_plan', action={**edit, **extra})
        assert wrong['kind'] == 'invalid_input' and next(iter(extra)) in wrong['message']
        assert 'summary' in wrong['hint'] and 'transaction' in wrong['hint'] and physical(project) == before
    plan = ok(client, 'assistant_plan', action=dict(edit, summary='Add ramp'))
    assert len(plan['diffs']) == 1 and physical(project) == before
    after = plan['diffs'][0]['after'].encode()
    for fragment in (b'name="Ramp"', b'mask = 0', b'clearance = 0.0', b'path="res://controller.gd"'):
        assert fragment in after
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED' and physical(project) == {**before, 'level.tscn': after}
    later = after + b'\n; later edit\n'
    scene.write_bytes(later)
    conflict = call(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert conflict['kind'] == 'conflict' and scene.read_bytes() == later
    scene.write_bytes(after)
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before
