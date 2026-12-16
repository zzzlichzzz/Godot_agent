"""Persist a local property override without changing the linked source scene."""
import json
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical
from tests.py.live.test_mcp_scene_composition import ROOT, SCENE, _apply, _edit, _links, _place, _undo
from tests.py.live.test_mcp_scene_ports import _bind, _refusal


pytestmark = pytest.mark.needs_live
MODULES = 'Player/Modules'
MOVEMENT = MODULES + '/Movement'
UID = 'uid://bc0srd1urk0p8'
BASIS = '0, 2, 0, -3, 0, 0, 0, 0, 4'


def _property(node, name, kind, value):
    return dict(op='set_node_property', node=node, property=name, value=dict(type=kind, value=value))


def _actor(project, saved):
    marker = project.parent / 'movement-script-ran'
    (project / 'flight.gd').write_bytes(b'extends Node\n')
    (project / 'movement.gd').write_text(
        'extends Node\nconst Flight = preload("res://flight.gd")\n'
        '@export var move_speed := 6.0\n@export var flight_module: Flight\n'
        f'static var mark = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    (project / 'actor.tscn').write_text(
        f'[gd_scene format=3 uid="{UID}"]\n'
        '[ext_resource type="Script" path="res://movement.gd" id="1"]\n'
        '[node name="Actor" type="Node3D"]\n'
        '[node name="Modules" type="Node3D" parent="."]\n'
        f'transform = Transform3D({BASIS}, 1, 2, 3)\n'
        '[node name="Movement" type="Node" parent="Modules"]\nscript = ExtResource("1")\n',
        encoding='utf-8')
    if saved:
        (project / 'assembly.tscn').write_text(
            '[gd_scene format=3]\n'
            f'[ext_resource type="PackedScene" uid="{UID}" path="res://actor.tscn" id="1"]\n'
            '[node name="Assembly" type="Node3D"]\n'
            '[node name="Player" parent="." unique_id=112900 instance=ExtResource("1")]\n'
            '[node name="Spare" parent="." instance=ExtResource("1")]\n', encoding='utf-8')
    return marker


def _overridden(text, name, parent):
    match = re.search(rf'^\[node name="{name}" parent="{parent}"([^\n]*)\]\n([^\[]*)', text, re.M)
    assert match is not None and 'type=' not in match[1] and 'instance=' not in match[1], text
    return match[1], match[2]


def _editable_paths(text):
    return set(re.findall(r'^\[editable path="([^"]+)"\]$', text, re.M))


def _assert_overrides(text, speed, saved):
    assert _links(text) == {name: (UID, 'res://actor.tscn') for name in ('Player', 'Spare')}
    assert _editable_paths(text) == {'Player'}
    attrs, movement = _overridden(text, 'Movement', MODULES)
    assert 'node_paths=PackedStringArray("flight_module")' in attrs
    assert f'move_speed = {speed}\n' in movement and 'flight_module = NodePath("../../../Flight")' in movement
    assert 'script =' not in movement and 'parent="Spare/Modules"' not in text
    assert f'transform = Transform3D({BASIS}, 3, -4, 5)' in _overridden(text, 'Modules', 'Player')[1]
    if saved:
        assert re.search(r'^\[node name="Player"[^\n]* unique_id=112900 ', text, re.M)


@pytest.mark.parametrize('saved', [False, True], ids=['create_scene', 'edit_scene'])
def test_override_instance_properties(mcp, saved):
    client, project = mcp
    marker = _actor(project, saved)
    operations = [
        _property(MOVEMENT, 'move_speed', 'float', 7.5),
        _property(MODULES, 'position', 'Vector3', [3, -4, 5]),
        dict(op='add_node', parent='.', name='Flight', type='Node'),
        dict(op='attach_script', node='Flight', script='res://flight.gd'),
        _bind('flight_module', 'Flight', node=MOVEMENT),
    ]
    action = dict(action='edit_scene', scene=SCENE, operations=operations) if saved else dict(
        action='create_scene', scene=SCENE, root=dict(name='Assembly', type='Node3D'),
        operations=[_place('Player', 'actor.tscn'), _place('Spare', 'actor.tscn'), *operations])
    before = physical(project)
    plan = ok(client, 'assistant_plan', action=action)
    assert physical(project) == before and not marker.exists()
    _assert_overrides(plan['diffs'][0]['after'], 7.5, saved)
    if saved:
        dependency = project / 'movement.gd'
        dependency.write_bytes(before[dependency.name] + b'\n')
        changed = physical(project)
        assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                    approved=True)['kind'] == 'stale_plan'
        assert physical(project) == changed
        dependency.write_bytes(before[dependency.name])
        plan = ok(client, 'assistant_plan', action=action)
    receipt = _apply(client, project, plan, before)
    composed = physical(project)

    repeat = _edit(client, _property(MOVEMENT, 'move_speed', 'float', 8.25))
    _assert_overrides(repeat['diffs'][0]['after'], 8.25, saved)
    repeat_receipt = _apply(client, project, repeat, composed)
    _undo(client, project, repeat, repeat_receipt, composed)

    if saved:
        # The eligible instance stays imported. This check runs *after* a successful
        # override in the same plan and must not inherit its temporary permission.
        change = _property(MOVEMENT, 'move_speed', 'float', 8.25)
        for operation, code in (
            (dict(op='attach_script', node=MOVEMENT, script='res://flight.gd', replace_existing=True), 'node_not_local'),
            (_property(MOVEMENT, 'move_speed', 'String', 'fast'), 'property_type'),
            (_property(MOVEMENT, 'script', 'Nil', None), 'property_forbidden'),
            (_property(MODULES, 'global_position', 'Vector3', [1, 2, 3]), 'property_missing'),
            (_bind('flight_module', '.', node=MOVEMENT), 'property_type'),
        ):
            assert _refusal(client, project, change, operation)['details']['native_code'] == code
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


def test_override_across_distinct_parent_and_owner_chains(mcp):
    client, project = mcp
    (project / 'cradle.tscn').write_bytes(ROOT + b'[node name="Slot" type="Node3D" parent="."]\n')
    (project / 'fitting.tscn').write_bytes(ROOT + b'[node name="Port" type="Node3D" parent="."]\n')
    (project / 'part.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://cradle.tscn" id="1"]\n'
        b'[ext_resource type="PackedScene" path="res://fitting.tscn" id="2"]\n'
        b'[node name="Part" type="Node3D"]\n[node name="Cradle" parent="." instance=ExtResource("1")]\n'
        b'[node name="Fitting" parent="Cradle/Slot" instance=ExtResource("2")]\n[editable path="Cradle"]\n')
    (project / 'assembly.tscn').write_bytes(ROOT)
    before = physical(project)
    fitting = 'Front/Cradle/Slot/Fitting'
    plan = _edit(client, _place('Front', 'part.tscn'), _place('Rear', 'part.tscn'),
                 _property(fitting + '/Port', 'visible', 'bool', False))
    after = plan['diffs'][0]['after']
    assert _links(after) == {name: ('', 'res://part.tscn') for name in ('Front', 'Rear')}
    assert _editable_paths(after) == {'Front', 'Front/Cradle', fitting}
    assert 'visible = false' in _overridden(after, 'Port', fitting)[1]
    assert after.count('name="Port"') == 1
    receipt = _apply(client, project, plan, before)
    composed = physical(project)
    position = _property(fitting + '/Port', 'position', 'Vector3', [7, 0, 0])
    repeat = _edit(client, position)
    # These saved instances have no scripts or deferred links. Their actual
    # (strictly loaded) PackedScene bytes must still guard confirmation.
    dependency = project / 'fitting.tscn'
    dependency.write_bytes(composed[dependency.name] + b'\n')
    changed = physical(project)
    refusal = call(client, 'assistant_confirm', plan_id=repeat['plan_id'], digest=repeat['digest'], approved=True)
    assert refusal.get('kind') == 'stale_plan', refusal
    assert physical(project) == changed
    dependency.write_bytes(composed[dependency.name])
    repeat = _edit(client, position)
    assert 'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 7, 0, 0)' in _overridden(
        repeat['diffs'][0]['after'], 'Port', fitting)[1]
    repeat_receipt = _apply(client, project, repeat, composed)
    _undo(client, project, repeat, repeat_receipt, composed)
    _undo(client, project, plan, receipt, before)
