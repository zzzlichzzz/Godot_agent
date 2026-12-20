"""Reported Node3D aliases persist through transform over source/installed MCP."""
import math
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical
from tests.py.live.test_mcp_scene_composition import ROOT, SCENE, _apply, _links, _undo


pytestmark = pytest.mark.needs_live
BASIS = '0, 2, 0, -3, 0, 0, 0, 0, 4'
AUTHORED = f'transform = Transform3D({BASIS}, 1, 2, 3)\n'


def _set(node, field, value, kind='Vector3'):
    return dict(op='set_node_property', node=node, property=field,
                value=dict(type=kind, value=value))


def _transform(text, name):
    block = re.search(rf'^\[node name="{name}"[^\n]*\]\n(.*?)(?=^\[|\Z)', text, re.M | re.S)
    assert block, (name, text)
    saved = re.search(r'^transform = Transform3D\(([^)]+)\)$', block.group(1), re.M)
    assert saved, (name, block.group(1))
    values = [float(value.strip()) for value in saved.group(1).split(',')]
    assert len(values) == 12
    return values


def _degrees_basis(scale):
    # Independent YXZ Euler expectation; TSCN serializes the basis row by row.
    x, y = map(math.radians, [-46, -41])
    sx, cx, sy, cy = math.sin(x), math.cos(x), math.sin(y), math.cos(y)
    columns = [(cy, 0, -sy), (sy * sx, cx, cy * sx), (sy * cx, -sx, cy * cx)]
    return [columns[column][row] * scale[column] for row in range(3) for column in range(3)]


def _reject(client, project, action, before, operations, code='property_type'):
    result = call(client, 'assistant_plan', action=dict(action, operations=operations))
    assert result['kind'] == 'invalid_input' and result['details']['native_code'] == code, result
    assert physical(project) == before


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('creating', [True, False], ids=['create', 'edit'])
def test_rotation_degrees_preserves_position_and_scale(mcp, creating):
    client, project = mcp
    prefix = [dict(op='add_node', parent='.', name='Sun', type='DirectionalLight3D')] if creating else []
    action = dict(action='create_scene' if creating else 'edit_scene', scene=SCENE)
    if creating:
        action['root'] = dict(name='Assembly', type='Node3D')
        scale, position = [1, 1, 1], [0, 0, 0]
    else:
        (project / 'assembly.tscn').write_bytes(ROOT +
            ('[node name="Sun" type="DirectionalLight3D" parent="."]\n' + AUTHORED).encode('utf-8'))
        scale, position = [3, 2, 4], [1, 2, 3]
    before = physical(project)
    operation = _set('Sun', 'rotation_degrees', [-46, -41, 0])
    plan = ok(client, 'assistant_plan', action=dict(action, operations=prefix + [operation]))
    assert _transform(plan['diffs'][0]['after'], 'Sun') == pytest.approx(
        _degrees_basis(scale) + position, rel=2e-5, abs=2e-5)
    _reject(client, project, action, before, prefix + [_set('Sun', 'rotation_degrees', 'angles', 'String')])
    _reject(client, project, action, before, prefix + [_set('Sun', 'global_rotation_degrees', [1, 2, 3])],
            code='property_missing')
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_scale_preserves_local_position_and_rotation(mcp):
    client, project = mcp
    (project / 'assembly.tscn').write_bytes(ROOT + AUTHORED.encode('utf-8') +
        b'[node name="Course" type="Node3D" parent="."]\n' +
        ('[node name="Local" type="CSGBox3D" parent="Course"]\n' + AUTHORED).encode('utf-8'))
    before = physical(project)
    operations = [_set(node, 'scale', [18, 0.5, 42]) for node in ('.', 'Course/Local')]
    action = dict(action='edit_scene', scene=SCENE, operations=operations)
    plan = ok(client, 'assistant_plan', action=action)
    for name in ('Assembly', 'Local'):
        assert _transform(plan['diffs'][0]['after'], name) == pytest.approx(
            [0, 0.5, 0, -18, 0, 0, 0, 0, 42, 1, 2, 3], rel=2e-5, abs=2e-5)
    _reject(client, project, action, before, [_set('Course/Local', 'scale', [1, 2], 'Vector2')])
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('saved', [False, True], ids=['new', 'saved'])
def test_spatial_aliases_preserve_instance_links_and_local_overrides(mcp, saved):
    client, project = mcp
    source = project / 'block.tscn'
    source.write_text('[gd_scene format=3 uid="uid://bc0srd1urk0p8"]\n'
        '[node name="Block" type="StaticBody3D"]\n' + AUTHORED +
        '[node name="Interior" type="CSGBox3D" parent="."]\n' + AUTHORED, encoding='utf-8')
    placements = [dict(op='instantiate_scene', parent='.', name=name, source_scene='res://block.tscn')
                  for name in ('Ground', 'Spare')]
    if saved:
        (project / 'assembly.tscn').write_bytes(
            b'[gd_scene format=3]\n'
            b'[ext_resource type="PackedScene" uid="uid://bc0srd1urk0p8" path="res://block.tscn" id="1"]\n'
            b'[node name="Assembly" type="Node3D"]\n'
            b'[node name="Ground" parent="." unique_id=212341 instance=ExtResource("1")]\n'
            b'[node name="Spare" parent="." instance=ExtResource("1")]\n')
        placements = []
    else:
        (project / 'assembly.tscn').write_bytes(ROOT)
    before = physical(project)
    operations = placements + [
        _set('Ground', 'scale', [18, 0.5, 42]),
        _set('Ground', 'position', [0, 0.25, -3]),
        _set('Ground/Interior', 'rotation_degrees', [-46, -41, 0]),
        _set('Ground/Interior', 'scale', [3, 4, 5]),
    ]
    action = dict(action='edit_scene', scene=SCENE, operations=operations)
    plan = ok(client, 'assistant_plan', action=action)
    after = plan['diffs'][0]['after']
    assert _links(after) == {name: ('uid://bc0srd1urk0p8', 'res://block.tscn') for name in ('Ground', 'Spare')}
    assert _transform(after, 'Ground') == pytest.approx(
        [0, 0.5, 0, -18, 0, 0, 0, 0, 42, 0, 0.25, -3], rel=2e-5, abs=2e-5)
    assert _transform(after, 'Interior') == pytest.approx(_degrees_basis([3, 4, 5]) + [1, 2, 3],
                                                       rel=2e-5, abs=2e-5)
    assert not re.search(r'^\[node name="Spare"[^\n]*\]\ntransform =', after, re.M)
    assert '[editable path="Ground"]' in after
    if saved:
        assert 'unique_id=212341' in after
    _reject(client, project, action, before, placements + [_set('Ground/Interior', 'scale', 'wide', 'String')])

    source.write_bytes(before['block.tscn'] + b'\n')
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict['kind'] == 'stale_plan' and physical(project) == {**before, 'block.tscn': source.read_bytes()}
    source.write_bytes(before['block.tscn'])
    plan = ok(client, 'assistant_plan', action=action)
    receipt = _apply(client, project, plan, before)
    assert source.read_bytes() == before['block.tscn']
    _undo(client, project, plan, receipt, before)
