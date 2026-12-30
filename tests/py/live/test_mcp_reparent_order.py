"""Standalone/preview reparent must survive native loading, not just parsing."""
import base64
import json
import os
import subprocess

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical


pytestmark = pytest.mark.needs_live
SCENE = 'res://player.tscn'
PARENT = 'Rig/HipsPivot/Waist/SpinePivot'
TRANSFORM = 'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 2, 3)\n'


def _native_tree(project):
    # No project script is executed by this independent loader.
    script = project.parent / 'native_tree.gd'
    script.write_text('extends SceneTree\nfunc _initialize():\n'
        '\tvar node = load("res://player.tscn").instantiate()\n'
        '\tvar paths = []\n\twalk(node, node, paths)\n'
        '\tprint("TREE:", JSON.stringify(paths))\n\tnode.free()\n\tquit()\n'
        'func walk(root_node, node, paths):\n'
        '\tpaths.append(str(root_node.get_path_to(node)))\n'
        '\tfor child in node.get_children():\n\t\twalk(root_node, child, paths)\n', encoding='utf-8', newline='\n')
    result = subprocess.run([os.environ['GODOT_AGENT_GODOT_BIN'], '--headless', '--path', str(project),
                             '--script', str(script)], capture_output=True, timeout=60)
    log = (result.stdout + result.stderr).decode('utf-8', 'replace')
    assert result.returncode == 0 and 'ERROR:' not in log and 'WARNING:' not in log, log
    return json.loads(next(line[5:] for line in log.splitlines() if line.startswith('TREE:')))


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('instance', [False, True], ids=['local', 'instance'])
def test_standalone_reparent_to_later_parent_keeps_native_subtree_and_write_guards(mcp, instance, feedback_executable):
    client, project = mcp
    source = project / 'head.tscn'
    source.write_text('[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n'
        '[node name="HeadPivot" type="Node3D"]\n'
        '[node name="Head" type="MeshInstance3D" parent="."]\n', encoding='utf-8', newline='\n')
    scene = project / 'player.tscn'
    if instance:
        resources = '[ext_resource type="PackedScene" path="res://head.tscn" id="1"]\n'
        moving = '[node name="HeadPivot" parent="Rig" instance=ExtResource("1")]\n' + TRANSFORM
    else:
        resources = ''
        moving = '[node name="HeadPivot" type="Node3D" parent="Rig"]\n' + TRANSFORM + (
            '[node name="Head" type="MeshInstance3D" parent="Rig/HeadPivot"]\n')
    scene.write_text('[gd_scene format=3]\n' + resources +
        '[node name="Player" type="Node3D"]\n[node name="Rig" type="Node3D" parent="."]\n' +
        moving + '[node name="HipsPivot" type="Node3D" parent="Rig"]\n'
        '[node name="Waist" type="Node3D" parent="Rig/HipsPivot"]\n'
        '[node name="SpinePivot" type="Node3D" parent="Rig/HipsPivot/Waist"]\n', encoding='utf-8', newline='\n')
    before = physical(project)
    action = dict(action='reparent_node', scene=SCENE, node='Rig/HeadPivot', new_parent=PARENT)
    preview = ok(client, 'node_reparent_preview', path=SCENE, node=action['node'], new_parent=PARENT)
    assert physical(project) == before and preview['affected_paths'] == [SCENE]
    assert base64.b64decode(preview['files'][0]['before_bytes'], validate=True) == before['player.tscn']
    plan = ok(client, 'assistant_plan', action=action)
    assert physical(project) == before
    after = plan['diffs'][0]['after']
    assert after.encode('utf-8') == base64.b64decode(preview['files'][0]['after_bytes'], validate=True)
    if feedback_executable is None:
        from python.runtime.panel_services import PanelServices
        panel = PanelServices(project, project.parent / 'panel-state')
        from python.runtime.bootstrap import build_agent
        agent = build_agent(project, profile='cli', state_dir=panel.state)
        panel_plan = agent.call('assistant_plan', dict(action=dict(action, target_node_path=action['node'])))
        assert panel_plan['ok'] and panel_plan['result']['diffs'] == plan['diffs']
        description = panel_plan['result'].description
        expected = [dict(diff, action='patch_file') for diff in panel.preview_diffs(plan['diffs'])]
        assert description['diffs'] == expected and physical(project) == before
    assert TRANSFORM in after
    assert after.index('name="SpinePivot"') < after.index('name="HeadPivot"')
    if instance:
        assert resources in after and 'instance=ExtResource("1")' in after
        assert 'name="Head"' not in after
    else:
        assert f'parent="{PARENT}/HeadPivot"' in after

    rejected = call(client, 'assistant_plan', action=dict(action, new_parent='Rig/HeadPivot/Head'))
    assert rejected['kind'] == 'invalid_input' and physical(project) == before
    scene.write_bytes(before['player.tscn'] + b'\n')
    changed = physical(project)
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict['kind'] == 'stale_plan' and physical(project) == changed
    scene.write_bytes(before['player.tscn'])
    plan = ok(client, 'assistant_plan', action=action)
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    assert physical(project) == {**before, 'player.tscn': plan['diffs'][0]['after'].encode('utf-8')}
    assert set(_native_tree(project)) == {'.', 'Rig', 'Rig/HipsPivot', 'Rig/HipsPivot/Waist', PARENT,
                                         PARENT + '/HeadPivot', PARENT + '/HeadPivot/Head'}
    assert source.read_bytes() == before['head.tscn']
    later = scene.read_bytes() + b'\n; later user change\n'
    scene.write_bytes(later)
    conflict = call(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert conflict['kind'] == 'conflict' and scene.read_bytes() == later
    scene.write_bytes(plan['diffs'][0]['after'].encode('utf-8'))
    ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert physical(project) == before
