"""Successive edits of authored PackedScene compositions through live MCP."""
import json
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical


pytestmark = pytest.mark.needs_live
SCENE = 'res://assembly.tscn'
ROOT = b'[gd_scene format=3]\n\n[node name="Assembly" type="Node3D"]\n'


def _place(name, source):
    return dict(op='instantiate_scene', parent='.', name=name, source_scene='res://' + source)


def _edit(client, *operations):
    return ok(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=operations))


def _apply(client, project, plan, before):
    (diff,) = plan['diffs']
    assert diff['path'] == SCENE and physical(project) == before
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    assert physical(project) == {**before, SCENE[6:]: diff['after'].encode('utf-8')}
    return receipt


def _undo(client, project, plan, receipt, before):
    result = ok(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert result['state'] == 'ROLLED_BACK' and physical(project) == before


def _links(text):
    resources = {ref[2]: (ref[0], ref[1]) for ref in re.findall(
        r'^\[ext_resource type="PackedScene"(?: uid="([^"]+)")? path="(res://[^"]+)" id="([^"]+)"\]',
        text, re.M)}
    return {name: resources[key] for name, key in re.findall(
        r'^\[node name="([^"]+)"[^\n]+ instance=ExtResource\("([^"]+)"\)\]', text, re.M)}


def test_reedit_saved_scene_preserves_packed_scene_links(mcp):
    client, project = mcp
    marker = project.parent / 'original-script-ran'
    (project / 'assembly.tscn').write_bytes(ROOT +
        b'\n[node name="Notice" type="Label" parent="."]\ntext = "First line\nA plain second line"\n')
    (project / 'rig.tscn').write_bytes(ROOT)
    (project / 'paint.gdshader').write_bytes(b'shader_type spatial;\n#include "pigment.gdshaderinc"\n')
    include = project / 'pigment.gdshaderinc'
    include.write_bytes(b'const float OPACITY = 1.0;\n')
    (project / 'storage.tscn').write_bytes(
        b'[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n'
        b'[ext_resource type="Shader" path="res://paint.gdshader" id="1"]\n'
        b'[node name="Storage" type="Node3D"]\nmetadata/paint = ExtResource("1")\n'
        b'[node name="Interior" type="Node3D" parent="."]\n')
    (project / 'vehicle.gd').write_bytes(
        ('@tool\nextends Node3D\nstatic var mark = FileAccess.open(%s, FileAccess.WRITE)\n'
         % json.dumps(marker.as_posix())).encode('utf-8'))
    (project / 'vehicle.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Script" path="res://vehicle.gd" id="1"]\n'
        b'[node name="Vehicle" type="Node3D"]\nscript = ExtResource("1")\n')
    before = physical(project)
    initial = _edit(client, _place('Rig', 'rig.tscn'), _place('Warehouse', 'storage.tscn'),
                    _place('NextWarehouse', 'storage.tscn'), _place('Vehicle', 'vehicle.tscn'))
    receipt = _apply(client, project, initial, before)
    composed = physical(project)
    links = _links(initial['diffs'][0]['after'])
    assert set(links) == {'Rig', 'Warehouse', 'NextWarehouse', 'Vehicle'}
    assert links['Warehouse'] == links['NextWarehouse'] == ('uid://bc0srd1urk0p8', 'res://storage.tscn')

    add_hud = dict(op='add_node', parent='.', name='Overlay', type='CanvasLayer')
    follow_up = _edit(client, add_hud)
    after = follow_up['diffs'][0]['after']
    assert _links(after) == links and 'name="Overlay" type="CanvasLayer"' in after
    assert 'name="Interior"' not in after and 'vehicle.gd' not in after
    assert 'text = "First line\nA plain second line"' in after
    assert physical(project) == composed and not marker.exists()

    include.write_bytes(b'const float OPACITY = 0.5;\n')
    changed = physical(project)
    assert call(client, 'assistant_confirm', plan_id=follow_up['plan_id'], digest=follow_up['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed and not marker.exists()
    include.write_bytes(composed[include.name])

    follow_up = _edit(client, add_hud)
    hud = _apply(client, project, follow_up, composed)
    _undo(client, project, follow_up, hud, composed)
    _undo(client, project, initial, receipt, before)
    assert not marker.exists()


def test_add_local_child_beneath_scene_instance(mcp):
    client, project = mcp
    (project / 'assembly.tscn').write_bytes(ROOT)
    (project / 'appliance.tscn').write_bytes(
        b'[gd_scene format=3]\n[node name="Appliance" type="Node3D"]\n'
        b'[node name="Slots" type="Node3D" parent="." unique_id=8122435]\n'
        b'[node name="Sockets" type="Node3D" parent="Slots" unique_id=8122436]\n')
    marker = project.parent / 'extension-script-ran'
    (project / 'extension.gd').write_bytes(
        ('extends Node\nstatic var mark = FileAccess.open(%s, FileAccess.WRITE)\n'
         % json.dumps(marker.as_posix())).encode('utf-8'))
    parent = 'Mounted/Slots/Sockets'
    before = physical(project)
    child = dict(op='add_node', parent=parent, name='Extension', type='Node')
    initial = _edit(client, _place('Mounted', 'appliance.tscn'), child,
                    dict(op='attach_script', node=parent + '/Extension', script='res://extension.gd'))
    after = initial['diffs'][0]['after']
    assert _links(after) == {'Mounted': ('', 'res://appliance.tscn')}
    assert f'name="Extension" type="Node" parent="{parent}"' in after
    assert '[editable path="Mounted"]' in after and 'path="res://extension.gd"' in after
    assert 'name="Slots"' not in after and 'name="Sockets"' not in after
    receipt = _apply(client, project, initial, before)
    composed = physical(project)

    rejected = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=[
        dict(child, parent='Mounted/Slots/Missing')]))
    assert rejected['details']['native_code'] == 'invalid_parent' and physical(project) == composed
    rejected = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=[
        dict(op='set_node_property', node=parent, property='visible', value={'type': 'bool', 'value': False})]))
    assert rejected['details']['native_code'] == 'node_not_local' and physical(project) == composed

    second = _edit(client, dict(child, name='Another'))
    assert f'name="Another" type="Node" parent="{parent}"' in second['diffs'][0]['after']
    assert f'name="Extension" type="Node" parent="{parent}"' in second['diffs'][0]['after']
    second_receipt = _apply(client, project, second, composed)
    _undo(client, project, second, second_receipt, composed)
    _undo(client, project, initial, receipt, before)
    assert not marker.exists()
