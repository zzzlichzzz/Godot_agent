"""Round trips of saved scene links and exported node fields over live MCP."""
import json
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, physical
from tests.py.live.test_mcp_scene_composition import ROOT, SCENE, _apply, _edit, _links, _place, _undo


pytestmark = pytest.mark.needs_live
HUD = dict(op='add_node', parent='.', name='Overlay', type='CanvasLayer')


def _canary(project, name, *, tool=False):
    marker = project.parent / (name + '-script-executed')
    (project / (name + '.gd')).write_text(
        ('@tool\n' if tool else '') + 'extends Node3D\n'
        f'static var mark = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    return marker


def _bind(property_name, destination, *, node='.'):
    return dict(op='set_node_property', node=node, property=property_name,
                value=dict(type='NodePath', value=destination))


def _refusal(client, project, *operations):
    before = physical(project)
    refusal = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=operations))
    assert not refusal['ok'] and physical(project) == before
    return refusal


def test_reedit_after_resave_with_unused_scene_declaration(mcp):
    client, project = mcp
    marker = _canary(project, 'environment', tool=True)
    (project / 'environment.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Script" path="res://environment.gd" id="1"]\n'
        b'[node name="Environment" type="Node3D"]\nscript = ExtResource("1")\n')
    (project / 'rack.tscn').write_bytes(ROOT)
    target = project / 'assembly.tscn'
    target.write_bytes(
        b'[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n'
        b'[ext_resource type="PackedScene" path="res://environment.tscn" id="unused"]\n'
        b'[ext_resource type="PackedScene" path="res://rack.tscn" id="rack"]\n'
        b'[node name="Assembly" type="Node3D" unique_id=1527411]\n'
        b'[node name="Rack" parent="." unique_id=1527412 instance=ExtResource("rack")]\n')
    before = physical(project)
    plan = _edit(client, HUD)
    after = plan['diffs'][0]['after']
    assert _links(after) == {'Rack': ('', 'res://rack.tscn')}
    assert 'unique_id=1527412' in after and 'name="Overlay" type="CanvasLayer"' in after
    assert 'environment.gd' not in after and not marker.exists()

    # The unused declaration was not loaded, but it is still in the guarded snapshot.
    dependency = project / 'environment.gd'
    dependency.write_bytes(before[dependency.name] + b'\n')
    changed = physical(project)
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed
    dependency.write_bytes(before[dependency.name])

    plan = _edit(client, HUD)
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)

    plan = _edit(client, HUD)
    receipt = _apply(client, project, plan, before)
    target.write_bytes(target.read_bytes().replace(b'name="Overlay"', b'name="RenamedInEditor"'))
    changed = physical(project)
    refusal = call(client, 'assistant_rollback', plan_id=plan['plan_id'], entry_id=receipt['entry_id'])
    assert refusal['kind'] == 'conflict' and refusal['details']['reason'] == 'post_state_mismatch'
    assert physical(project) == changed and not marker.exists()


def test_bind_label_port_from_non_root_node(mcp):
    client, project = mcp
    (project / 'coordinator.gd').write_bytes(b'extends Node\n@export var status: Label\n')
    (project / 'assembly.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Script" path="res://coordinator.gd" id="1"]\n'
        b'[node name="Assembly" type="Node3D"]\n[node name="Coordinator" type="Node" parent="."]\n'
        b'script = ExtResource("1")\n[node name="Notice" type="Label" parent="."]\n'
        b'[node name="Mirror" type="RemoteTransform3D" parent="."]\n')
    before = physical(project)
    for invalid in ('.', 'Missing'):
        refusal = _refusal(client, project, _bind('status', invalid, node='Coordinator'))
        assert refusal['kind'] == 'invalid_input' and 'native_code' in refusal['details']
    plan = _edit(client, _bind('status', 'Notice', node='Coordinator'),
                 _bind('remote_path', 'Notice', node='Mirror'))
    after = plan['diffs'][0]['after']
    assert 'node_paths=PackedStringArray("status")' in after
    assert 'status = NodePath("../Notice")' in after
    assert 'remote_path = NodePath("Notice")' in after
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    follow_up = _edit(client, HUD)
    assert 'status = NodePath("../Notice")' in follow_up['diffs'][0]['after']
    hud = _apply(client, project, follow_up, saved)
    _undo(client, project, follow_up, hud, saved)
    _undo(client, project, plan, receipt, before)


def test_bind_alias_to_link_only_root_and_reedit(mcp):
    client, project = mcp
    marker = _canary(project, 'backend', tool=True)
    (project / 'backend.tscn').write_bytes(
        b'[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n'
        b'[ext_resource type="Script" path="res://backend.gd" id="1"]\n'
        b'[node name="Backend" type="Node3D"]\nscript = ExtResource("1")\n'
        b'[node name="Interior" type="Node3D" parent="."]\n')
    (project / 'coordinator.gd').write_bytes(
        b'extends Node3D\nconst Backend = preload("res://backend.gd")\n'
        b'@export var unit: Backend\n@export var status: Label\n')
    (project / 'assembly.tscn').write_bytes(ROOT)
    before = physical(project)
    attach = dict(op='attach_script', node='.', script='res://coordinator.gd')
    place = _place('Mounted', 'backend.tscn')
    label = dict(op='add_node', parent='.', name='Notice', type='Label')
    # Native type alone must not silently accept the wrong script or grant access inside the link.
    mismatch = _refusal(client, project, attach, _bind('unit', '.'))
    assert mismatch['details']['native_code'] == 'property_type'
    assert _refusal(client, project, place, attach, _bind('unit', 'Mounted/Interior'))['kind'] == 'denied'

    plan = _edit(client, place, attach, label, _bind('unit', 'Mounted'), _bind('status', 'Notice'))
    after = plan['diffs'][0]['after']
    links = {'Mounted': ('uid://bc0srd1urk0p8', 'res://backend.tscn')}
    assert _links(after) == links
    assert re.search(r'node_paths=PackedStringArray\((?:"unit", "status"|"status", "unit")\)', after)
    assert 'unit = NodePath("Mounted")' in after and 'status = NodePath("Notice")' in after
    assert 'backend.gd' not in after and 'Interior' not in after and not marker.exists()
    receipt = _apply(client, project, plan, before)
    saved = physical(project)

    next_plan = _edit(client, HUD)
    preview = next_plan['diffs'][0]['after']
    assert _links(preview) == links and 'name="Overlay" type="CanvasLayer"' in preview
    assert 'unit = NodePath("Mounted")' in preview and 'status = NodePath("Notice")' in preview
    next_receipt = _apply(client, project, next_plan, saved)
    _undo(client, project, next_plan, next_receipt, saved)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()
