"""TerrainEdits composition must not be blocked by an unrelated Resource default."""
import json

import pytest

from tests.py.live.test_mcp_feedback import call, ok, physical
from tests.py.live.test_mcp_saved_resource_links import _assert_sky, _sky, resource_mcp
from tests.py.live.test_mcp_scene_composition import _apply, _edit, _undo
from tests.py.live.test_mcp_scene_ports import _bind


pytestmark = pytest.mark.needs_live


def _world(project):
    sky_marker = _sky(project)
    marker = project.parent / 'coordinator-executed'
    (project / 'coordinator.gd').write_text(
        'extends Node\nconst EditStore = preload("res://edit_store.gd")\n'
        '@export var edit_store: EditStore\n'
        '@export var foundation_material: ShaderMaterial = preload("res://stone.tres")\n'
        '@export var cleared_material: Material = preload("res://stone.tres")\n'
        '@export var saved_material: ShaderMaterial = preload("res://stone.tres")\n'
        '@export var optional_material: Resource\n'
        f'static var canary = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    (project / 'edit_store.gd').write_text(
        'extends Node\n@export var seed: int = 7\n'
        f'static var canary = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    (project / 'stone.tres').write_bytes(
        b'[gd_resource type="ShaderMaterial" format=3 uid="uid://ckep6400kwx34"]\n'
        b'[ext_resource type="Shader" path="res://stone.gdshader" id="1"]\n'
        b'[resource]\nshader = ExtResource("1")\nshader_parameter/opacity = 0.75\n')
    (project / 'stone.gdshader').write_bytes(b'shader_type spatial;\n#include "stone.gdshaderinc"\n')
    (project / 'stone.gdshaderinc').write_bytes(b'uniform float opacity = 0.75;\n')
    assembly = project / 'assembly.tscn'
    assembly.write_bytes(assembly.read_bytes().replace(b'[sub_resource',
        b'[ext_resource type="Script" path="res://coordinator.gd" id="world"]\n[sub_resource', 1) +
        b'\n[node name="GeneratedWorld" type="Node" parent="."]\nscript = ExtResource("world")\n'
        b'cleared_material = null\nsaved_material = SubResource("ShaderMaterial_g22g8")\n')
    return sky_marker, marker


def _retained(text):
    _assert_sky(text)
    assert 'foundation_material = ' not in text, 'an absent default became a saved override'
    assert 'optional_material = ' not in text
    assert 'cleared_material = null' in text, 'an explicit cleared default was lost'
    assert 'saved_material = SubResource(' in text and 'shader_parameter/daylight = 0.75' in text
    assert 'path="res://stone.tres"' not in text, 'the inert default leaked into the scene'


def test_add_terrain_edits_with_resource_default_and_repeat_edit(resource_mcp):
    client, project = resource_mcp
    markers = _world(project)
    before = physical(project)
    operations = [
        dict(op='add_node', parent='GeneratedWorld', name='TerrainEdits', type='Node'),
        dict(op='attach_script', node='GeneratedWorld/TerrainEdits', script='res://edit_store.gd'),
        _bind('edit_store', 'GeneratedWorld/TerrainEdits', node='GeneratedWorld'),
    ]
    plan = _edit(client, *operations)
    _retained(plan['diffs'][0]['after'])
    assert physical(project) == before and not any(marker.exists() for marker in markers)
    assert ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=False)['state'] == 'REJECTED'
    assert physical(project) == before
    for name in ('stone.tres', 'stone.gdshaderinc'):
        plan = _edit(client, *operations)
        (project / name).write_bytes(before[name] + b'\n')
        changed = physical(project)
        assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)['kind'] == 'stale_plan'
        assert physical(project) == changed
        (project / name).write_bytes(before[name])
    plan = _edit(client, *operations)
    text = plan['diffs'][0]['after']
    _retained(text)
    assert 'name="TerrainEdits" type="Node" parent="GeneratedWorld"' in text
    assert 'edit_store = NodePath("TerrainEdits")' in text and 'path="res://edit_store.gd"' in text
    receipt = _apply(client, project, plan, before)
    composed = physical(project)
    repeat = _edit(client, dict(op='add_node', parent='.', name='UnrelatedHUD', type='Label'))
    _retained(repeat['diffs'][0]['after'])
    repeated = _apply(client, project, repeat, composed)
    _undo(client, project, repeat, repeated, composed)
    _undo(client, project, plan, receipt, before)
    assert not any(marker.exists() for marker in markers)
