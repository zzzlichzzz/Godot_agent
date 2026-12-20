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


@pytest.mark.parametrize('nested', [False, True], ids=['single', 'nested'])
def test_add_local_child_beneath_scene_instance(mcp, nested):
    client, project = mcp
    (project / 'assembly.tscn').write_bytes(ROOT)
    (project / ('cassette.tscn' if nested else 'appliance.tscn')).write_bytes(
        b'[gd_scene format=3]\n[node name="Body" type="Node3D"]\n'
        b'[node name="Slots" type="Node3D" parent="." unique_id=8122435]\n'
        b'[node name="Sockets" type="Node3D" parent="Slots" unique_id=8122436]\n')
    if nested:
        (project / 'appliance.tscn').write_bytes(
            b'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://cassette.tscn" id="1"]\n'
            b'[node name="Appliance" type="Node3D"]\n[node name="Cassette" parent="." instance=ExtResource("1")]\n')
    marker = project.parent / 'extension-script-ran'
    (project / 'extension.gd').write_bytes(
        ('extends Node\nstatic var mark = FileAccess.open(%s, FileAccess.WRITE)\n'
         % json.dumps(marker.as_posix())).encode('utf-8'))
    container = 'Mounted/Cassette' if nested else 'Mounted'
    parent = f'{container}/Slots/Sockets'
    before = physical(project)
    child = dict(op='add_node', parent=parent, name='Extension', type='Node')
    initial = _edit(client, _place('Mounted', 'appliance.tscn'), child,
                    dict(op='attach_script', node=parent + '/Extension', script='res://extension.gd'))
    after = initial['diffs'][0]['after']
    assert _links(after) == {'Mounted': ('', 'res://appliance.tscn')}
    assert f'name="Extension" type="Node" parent="{parent}"' in after
    assert set(re.findall(r'^\[editable path="([^"]+)"\]$', after, re.M)) == {'Mounted', container}
    assert 'path="res://extension.gd"' in after
    assert 'name="Slots"' not in after and 'name="Sockets"' not in after
    receipt = _apply(client, project, initial, before)
    composed = physical(project)

    rejected = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=[
        dict(child, parent=f'{container}/Slots/Missing')]))
    assert rejected['details']['native_code'] == 'invalid_parent' and physical(project) == composed
    rejected = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE, operations=[
        dict(op='attach_script', node=parent, script='res://extension.gd')]))
    assert rejected['details']['native_code'] == 'node_not_local' and physical(project) == composed

    second = _edit(client, dict(child, name='Another'))
    assert f'name="Another" type="Node" parent="{parent}"' in second['diffs'][0]['after']
    assert f'name="Extension" type="Node" parent="{parent}"' in second['diffs'][0]['after']
    second_receipt = _apply(client, project, second, composed)
    _undo(client, project, second, second_receipt, composed)
    _undo(client, project, initial, receipt, before)
    assert not marker.exists()


def test_add_local_child_across_distinct_parent_and_owner_chains(mcp):
    client, project = mcp
    (project / 'cradle.tscn').write_bytes(ROOT + b'[node name="Slot" type="Node3D" parent="."]\n')
    (project / 'fitting.tscn').write_bytes(ROOT + b'[node name="Port" type="Node3D" parent="."]\n')
    # Fitting belongs to Part, not Cradle, even though it is physically inside Cradle.
    (project / 'part.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://cradle.tscn" id="1"]\n'
        b'[ext_resource type="PackedScene" path="res://fitting.tscn" id="2"]\n'
        b'[node name="Part" type="Node3D"]\n[node name="Cradle" parent="." instance=ExtResource("1")]\n'
        b'[node name="Fitting" parent="Cradle/Slot" instance=ExtResource("2")]\n[editable path="Cradle"]\n')
    (project / 'assembly.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="PackedScene" path="res://part.tscn" id="1"]\n'
        b'[node name="Assembly" type="Node3D"]\n[node name="Front" parent="." instance=ExtResource("1")]\n'
        b'[node name="Rear" parent="." instance=ExtResource("1")]\n')
    before = physical(project)
    parent = 'Front/Cradle/Slot/Fitting/Port'
    plan = _edit(client, dict(op='add_node', parent=parent, name='Marker', type='Marker3D'))
    after = plan['diffs'][0]['after']
    assert f'name="Marker" type="Marker3D" parent="{parent}"' in after
    assert _links(after) == {name: ('', 'res://part.tscn') for name in ('Front', 'Rear')}
    assert set(re.findall(r'^\[editable path="([^"]+)"\]$', after, re.M)) == {
        'Front', 'Front/Cradle', 'Front/Cradle/Slot/Fitting'}
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_persist_local_3d_rotation_in_composition(mcp):
    client, project = mcp
    target = project / 'assembly.tscn'
    target.write_bytes(ROOT + b'[node name="Course" type="Node3D" parent="."]\n')
    before = physical(project)
    operations = [
        dict(op='add_node', parent='Course', name='WalkUp', type='CSGBox3D'),
        dict(op='set_node_property', node='Course/WalkUp', property='position',
             value=dict(type='Vector3', value=[3.5, 0.5, 8.7])),
        dict(op='set_node_property', node='Course/WalkUp', property='rotation',
             value=dict(type='Vector3', value=[0.1194289, 0, 0])),
        dict(op='set_node_property', node='Course/WalkUp', property='size',
             value=dict(type='Vector3', value=[1, 0.18, 1.51])),
        dict(op='set_node_property', node='Course/WalkUp', property='use_collision',
             value=dict(type='bool', value=True)),
    ]
    plan = _edit(client, *operations)
    after = plan['diffs'][0]['after']
    block = re.search(r'^\[node name="WalkUp"[^\n]*\]\ntransform = Transform3D\(([^)]+)\)', after, re.M)
    assert block, after
    transform = [float(value.strip()) for value in block.group(1).split(',')]
    assert len(transform) == 12
    assert transform[:9] != [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    assert transform[9:] == [3.5, 0.5, 8.7]
    invalid_operations = operations[:2] + [dict(
        operations[2], value=dict(type='String', value='uphill'))] + operations[3:]
    refusal = call(client, 'assistant_plan', action=dict(
        action='edit_scene', scene=SCENE, operations=invalid_operations))
    assert refusal['kind'] == 'invalid_input' and refusal['details']['native_code'] == 'property_type'
    assert physical(project) == before
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_set_exports_on_scripted_local_nodes_created_in_a_prior_plan(mcp):
    client, project = mcp
    (project / 'course_block.gd').write_text(
        'extends StaticBody3D\n'
        '@export var course_x: float = 0.0\n'
        '@export var course_y: float = 0.0\n'
        '@export var course_z: float = 0.0\n'
        '@export var block_size_x: float = 1.0\n'
        '@export var block_size_y: float = 1.0\n'
        '@export var block_size_z: float = 1.0\n'
        '@export var palette_index: int = 0\n'
        'const PALETTE: Array[Color] = [\n'
        '    Color(0.24, 0.34, 0.38, 1.0),\n'
        '    Color(0.78, 0.39, 0.19, 1.0),\n'
        '    Color(0.17, 0.47, 0.61, 1.0),\n'
        '    Color(0.28, 0.36, 0.39, 1.0),\n'
        '    Color(0.12, 0.19, 0.22, 1.0),\n'
        ']\n'
        '@onready var _visual: MeshInstance3D = get_node(^"Visual") as MeshInstance3D\n'
        '@onready var _collision: CollisionShape3D = get_node(^"CollisionShape3D") as CollisionShape3D\n'
        'func _ready() -> void:\n'
        '    position = Vector3(course_x, course_y, course_z)\n'
        '    var block_size := Vector3(block_size_x, block_size_y, block_size_z)\n'
        '    if block_size.x <= 0.0 or block_size.y <= 0.0 or block_size.z <= 0.0:\n'
        '        push_error("ParkourCourseBlock requires positive dimensions")\n'
        '        collision_layer = 0\n'
        '        return\n'
        '    if _visual == null or _collision == null:\n'
        '        push_error("ParkourCourseBlock requires authored Visual and CollisionShape3D children")\n'
        '        collision_layer = 0\n'
        '        return\n'
        '    var box_mesh := BoxMesh.new()\n'
        '    box_mesh.size = block_size\n'
        '    var material := StandardMaterial3D.new()\n'
        '    material.albedo_color = PALETTE[clampi(palette_index, 0, PALETTE.size() - 1)]\n'
        '    material.roughness = 0.86\n'
        '    box_mesh.material = material\n'
        '    _visual.mesh = box_mesh\n'
        '    var box_shape := BoxShape3D.new()\n'
        '    box_shape.size = block_size\n'
        '    _collision.shape = box_shape\n', encoding='utf-8')
    target = project / 'assembly.tscn'
    target.write_bytes(ROOT + b'[node name="Course" type="Node3D" parent="."]\n')
    before = physical(project)
    creation = []
    for name in ('WalkUp', 'WalkEdge', 'WalkDown'):
        node = 'Course/' + name
        creation.extend([
            dict(op='add_node', parent='Course', name=name, type='StaticBody3D'),
            dict(op='attach_script', node=node, script='res://course_block.gd'),
            dict(op='add_node', parent=node, name='Visual', type='MeshInstance3D'),
            dict(op='add_node', parent=node, name='CollisionShape3D', type='CollisionShape3D'),
        ])
    creation.append(dict(op='add_node', parent='.', name='WalkMarker', type='Label3D'))
    create = _edit(client, *creation)
    receipt = _apply(client, project, create, before)
    composed = physical(project)
    block_values = {
        'WalkUp': [('course_x', 3.5), ('course_y', 0.500641084536177),
                   ('course_z', 8.73927693014434), ('block_size_y', 0.18),
                   ('block_size_z', 1.5107613974417007), ('palette_index', 2)],
        'WalkEdge': [('course_x', 3.5), ('course_y', 0.59), ('course_z', 5.0),
                     ('block_size_y', 0.18), ('block_size_z', 6.0), ('palette_index', 2)],
        'WalkDown': [('course_x', 3.5), ('course_y', 0.500641084536177),
                     ('course_z', 1.2607230698556589), ('block_size_y', 0.18),
                     ('block_size_z', 1.5107613974417007), ('palette_index', 2)],
    }
    operations = []
    for name, values in block_values.items():
        node = 'Course/' + name
        operations.extend(dict(op='set_node_property', node=node, property=field,
                               value=dict(type='int' if field == 'palette_index' else 'float', value=value))
                          for field, value in values)
    operations.extend([
        dict(op='set_node_property', node='Course/WalkUp', property='rotation',
             value=dict(type='Vector3', value=[0.11942892601833845, 0, 0])),
        dict(op='set_node_property', node='Course/WalkDown', property='rotation',
             value=dict(type='Vector3', value=[-0.11942892601833845, 0, 0])),
    ])
    plan = ok(client, 'assistant_plan', action=dict(
        action='plan', description='Боковая полоса на скриптовых блоках',
        steps=[dict(action='edit_scene', scene=SCENE, operations=operations)]))
    after = plan['diffs'][0]['after']
    for name, values in block_values.items():
        match = re.search(rf'^\[node name="{name}"[^\n]*\]\n(.*?)(?=^\[node |\Z)', after, re.M | re.S)
        assert match, name
        for field, expected in values:
            saved = re.search(rf'^{re.escape(field)} = ([0-9.eE+-]+)$', match.group(1), re.M)
            assert saved and float(saved.group(1)) == pytest.approx(expected), (name, field, match.group(1))
    wrong_type = call(client, 'assistant_plan', action=dict(
        action='edit_scene', scene=SCENE, operations=[dict(
            op='set_node_property', node='Course/WalkUp', property='course_x',
            value=dict(type='String', value='three point five'))]))
    assert wrong_type['kind'] == 'invalid_input' and wrong_type['details']['native_code'] == 'property_type'
    assert physical(project) == composed
    changed = _apply(client, project, plan, composed)
    _undo(client, project, plan, changed, composed)
    _undo(client, project, create, receipt, before)


@pytest.mark.parametrize('saved', [False, True], ids=['new', 'saved'])
def test_persist_local_3d_position_in_composition(mcp, saved):
    client, project = mcp
    uid, source = 'uid://bc0srd1urk0p8', 'res://rover.tscn'
    basis = '0, 2, 0, -3, 0, 0, 0, 0, 4'
    (project / 'rover.tscn').write_text(
        f'[gd_scene format=3 uid="{uid}"]\n[node name="Rover" type="Node3D"]\n'
        f'transform = Transform3D({basis}, 1, 2, 3)\n'
        '[node name="Interior" type="Marker3D" parent="."]\n', encoding='utf-8')
    target = project / 'assembly.tscn'
    instances = [_place('Rover', 'rover.tscn'), _place('Spare', 'rover.tscn')]
    if saved:
        target.write_bytes((f'[gd_scene format=3]\n'
                            f'[ext_resource type="PackedScene" uid="{uid}" path="{source}" id="1"]\n'
                            '[node name="Assembly" type="Node3D"]\n'
                            '[node name="Rover" parent="." unique_id=212341 instance=ExtResource("1")]\n'
                            f'transform = Transform3D({basis}, 5, 6, 7)\n'
                            '[node name="Spare" parent="." instance=ExtResource("1")]\n'
                            '[editable path="Rover"]\n').encode('utf-8'))
        instances = []
    else:
        target.write_bytes(ROOT)
    before = physical(project)

    def move(node, coordinates, kind='Vector3', property_name='position'):
        return dict(op='set_node_property', node=node, property=property_name,
                    value=dict(type=kind, value=coordinates))

    plan = _edit(client, *instances, move('Rover', [24.5, 3, -12]), move('.', [2, 3, 4]))
    after = plan['diffs'][0]['after']
    assert _links(after) == {name: (uid, source) for name in ('Rover', 'Spare')}
    assert re.search(r'^\[node name="Rover"[^\n]*\]\n' +
                     re.escape(f'transform = Transform3D({basis}, 24.5, 3, -12)'), after, re.M)
    assert 'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 2, 3, 4)' in after
    assert not re.search(r'^\[node name="Spare"[^\n]*\]\ntransform =', after, re.M)
    assert 'name="Interior"' not in after
    if saved:
        assert 'unique_id=212341' in after
    receipt = _apply(client, project, plan, before)
    composed = physical(project)
    for operation, code in (
        (move('Rover/Interior', [1, 2, 3], property_name='global_position'), 'property_missing'),
        (move('Rover', [1, 2], 'Vector2'), 'property_type'),
        (move('Rover', [1, 2, 3], property_name='global_position'), 'property_missing'),
    ):
        refusal = call(client, 'assistant_plan', action=dict(action='edit_scene', scene=SCENE,
                                                             operations=[operation]))
        assert refusal['kind'] == 'invalid_input' and refusal['details']['native_code'] == code
        assert physical(project) == composed
    _undo(client, project, plan, receipt, before)
