"""Saved @tool instance resource overrides survive an unrelated MCP scene edit."""
import json
import os
from pathlib import Path
import re

import pytest

from tests.py.live.test_mcp_feedback import call, ok, physical
from tests.py.live.test_mcp_scene_composition import _apply, _edit, _links, _undo
from tests.py.live.test_mcp_scene_ports import HUD, _bind
from tests.py.live.test_scene_plan_plugins import Stdio


pytestmark = pytest.mark.needs_live
UID = 'uid://du7ism4rfbd8h'


@pytest.fixture(params=[False, True], ids=['source', 'installed-exe'])
def resource_mcp(tmp_path, monkeypatch, request):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if request.param else None
    if not godot.is_file() or (request.param and not executable.is_file()):
        pytest.skip('real Godot and explicit installed EXE required; skip is not acceptance')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    monkeypatch.delenv('GODOT_AGENT_MCP_EDITOR_STATE', raising=False)
    monkeypatch.setenv('GODOT_AGENT_VERIFY_HEADLESS', '1')
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        yield client, project
    finally:
        client.close()


def _sky(project):
    marker = project.parent / 'sky-source-executed'
    (project / 'sky.gd').write_text(
        '@tool\nextends Node3D\n@export var sky_material: ShaderMaterial\n'
        '@export var animate := true:\n\tset(value):\n\t\tanimate = value\n'
        f'static var canary = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    (project / 'sky.gdshader').write_bytes(b'shader_type spatial;\nuniform float daylight = 1.0;\n')
    (project / 'sky.tscn').write_text(
        f'[gd_scene format=3 uid="{UID}"]\n'
        '[ext_resource type="Script" path="res://sky.gd" id="1"]\n'
        '[sub_resource type="ShaderMaterial" id="Sky_base"]\n'
        '[node name="Sky" type="Node3D"]\nscript = ExtResource("1")\n'
        'sky_material = SubResource("Sky_base")\n'
        '[node name="Interior" type="Node" parent="."]\n', encoding='utf-8')
    (project / 'assembly.tscn').write_text(
        '[gd_scene format=3 uid="uid://rhja88xwqw23"]\n'
        f'[ext_resource type="PackedScene" uid="{UID}" path="res://sky.tscn" id="2_5oubf"]\n'
        '[ext_resource type="Shader" path="res://sky.gdshader" id="3_5oubf"]\n'
        '[sub_resource type="ShaderMaterial" id="ShaderMaterial_g22g8"]\n'
        'resource_local_to_scene = true\nshader = ExtResource("3_5oubf")\n'
        'shader_parameter/daylight = 0.75\n'
        '[node name="Assembly" type="Node3D"]\n'
        '[node name="WorldEnvironmentRig" parent="." unique_id=458846159 instance=ExtResource("2_5oubf")]\n'
        'sky_material = SubResource("ShaderMaterial_g22g8")\n', encoding='utf-8')
    return marker


def _assert_sky(after):
    assert _links(after) == {'WorldEnvironmentRig': (UID, 'res://sky.tscn')}
    assert 'unique_id=458846159' in after
    material = re.search(r'^sky_material = SubResource\("([^"]+)"\)$', after, re.M)[1]
    assert f'[sub_resource type="ShaderMaterial" id="{material}"]' in after
    assert 'resource_local_to_scene = true' in after and 'shader_parameter/daylight = 0.75' in after
    assert 'path="res://sky.gdshader"' in after
    assert 'sky.gd"' not in after and 'Interior' not in after and 'canary' not in after


def test_saved_tool_material_with_terrain_and_repeat_edit(resource_mcp):
    client, project = resource_mcp
    marker = _sky(project)
    (project / 'coordinator.gd').write_bytes(b'extends Node\n@export var terrain: Node3D\n')
    operations = [
        dict(op='add_node', parent='.', name='GeneratedTerrain', type='Node3D'),
        dict(op='add_node', parent='.', name='TerrainFoundation', type='CSGBox3D'),
        dict(op='set_node_property', node='TerrainFoundation', property='use_collision',
             value=dict(type='bool', value=True)),
        dict(op='add_node', parent='.', name='GeneratedWorld', type='Node'),
        dict(op='attach_script', node='GeneratedWorld', script='res://coordinator.gd'),
        _bind('terrain', 'GeneratedTerrain', node='GeneratedWorld'),
    ]
    before = physical(project)
    plan = _edit(client, *operations)
    _assert_sky(plan['diffs'][0]['after'])
    assert physical(project) == before and not marker.exists()
    rejected = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=False)
    assert rejected['state'] == 'REJECTED' and physical(project) == before

    plan = _edit(client, *operations)
    dependency = project / 'sky.gd'
    dependency.write_bytes(before['sky.gd'] + b'\n')
    changed = physical(project)
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed
    dependency.write_bytes(before['sky.gd'])

    plan = _edit(client, *operations)
    after = plan['diffs'][0]['after']
    _assert_sky(after)
    assert 'use_collision = true' in after and 'terrain = NodePath("../GeneratedTerrain")' in after
    receipt = _apply(client, project, plan, before)
    composed = physical(project)
    repeat = _edit(client, HUD)
    _assert_sky(repeat['diffs'][0]['after'])
    repeated = _apply(client, project, repeat, composed)
    _undo(client, project, repeat, repeated, composed)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()
