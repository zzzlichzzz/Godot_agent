"""Resource edits over stdio: schema, dependency guards and exact approved bytes."""
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, ok, physical


pytestmark = [pytest.mark.needs_live, pytest.mark.parametrize(
    'feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])]


def resource(kind, uid=''):
    field = f' uid="uid://{uid}"' if uid else ''
    return f'[gd_resource type="{kind}" format=3{field}]\n\n[resource]\n'.encode()


def reference(name):
    return dict(type='ResourcePath', value='res://' + name)


def edit(name, operation):
    return dict(action='edit_resource', resource='res://' + name, operations=[operation])


def preview(client, project, action):
    before = physical(project)
    plan = ok(client, 'assistant_plan', action=action)
    assert plan['state'] == 'PREPARED' and physical(project) == before
    diff, = plan['diffs']
    assert diff['path'] == action.get('resource', action.get('scene'))
    return plan


def stale(client, project, action, dependency):
    plan = preview(client, project, action)
    file = project / dependency
    raw = file.read_bytes()
    file.write_bytes(raw + b'\n')
    changed = physical(project)
    conflict = call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert conflict.get('kind') == 'stale_plan', conflict
    assert physical(project) == changed
    file.write_bytes(raw)


def apply(client, project, plan):
    before = physical(project)
    diff, = plan['diffs']
    receipt = ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert receipt['state'] == 'COMMITTED'
    assert physical(project) == {**before, diff['path'][6:]: diff['after'].encode()}
    return receipt


def undo(client, project, receipt, before):
    result = ok(client, 'assistant_rollback', plan_id=receipt['plan_id'], entry_id=receipt['entry_id'])
    assert result['state'] == 'ROLLED_BACK' and physical(project) == before


def test_edit_resource_exposes_disjoint_value_types_in_tools_list(mcp):
    client, _ = mcp
    schema = next(t['inputSchema'] for t in client.rpc('tools/list')['tools'] if t['name'] == 'assistant_plan')
    ops = schema['properties']['action']['properties']['operations']['items']['oneOf']
    for name in ('set_property', 'theme_set_item', 'animation_add_value_track'):
        fields, = (v['properties'] for v in ops if v['properties'].get('op', {}).get('enum') == [name])
        if name == 'animation_add_value_track':
            fields = fields['keys']['items']['properties']
        values = fields['value']['oneOf']
        tags = [tag for v in values for tag in v['properties']['type']['enum']]
        assert len(tags) == len(set(tags)) and {'ResourcePath', 'NewSubresource', 'Color'} <= set(tags)
        ref, = (v for v in values if 'ResourcePath' in v['properties']['type']['enum'])
        assert ref['properties']['value']['type'] == 'string' and ref['properties']['value']['minLength'] == 1


def test_theme_requires_the_style_approved_at_preview(mcp):
    client, project = mcp
    (project / 'theme.tres').write_bytes(resource('Theme', 'cyncsb'))
    (project / 'box.tres').write_bytes(resource('StyleBoxFlat'))
    action = edit('theme.tres', dict(op='theme_set_item', data_type='stylebox', theme_type='Button',
                                     name='normal', value=reference('box.tres')))
    before = physical(project)
    stale(client, project, action, 'box.tres')
    plan = preview(client, project, action)
    after = plan['diffs'][0]['after']
    assert 'uid="uid://cyncsb"' in after.splitlines()[0] and 'Button/styles/normal = ExtResource(' in after
    assert 'path="res://box.tres"' in after
    receipt = apply(client, project, plan)
    (project / 'box.tres').write_bytes(before['box.tres'] + b'\n')
    undo(client, project, receipt, {**before, 'box.tres': before['box.tres'] + b'\n'})


def test_material_without_uid_gets_one_verified_uid_and_guards_its_chain(mcp):
    client, project = mcp
    (project / 'base.tres').write_bytes(resource('StandardMaterial3D'))
    (project / 'next.tres').write_bytes(
        b'[gd_resource type="StandardMaterial3D" format=3]\n\n'
        b'[ext_resource type="Material" path="res://last.tres" id="1"]\n\n'
        b'[resource]\nnext_pass = ExtResource("1")\n')
    (project / 'last.tres').write_bytes(resource('StandardMaterial3D'))
    before = physical(project)
    action = edit('base.tres', dict(op='set_property', target=[], property='next_pass', value=reference('next.tres')))
    stale(client, project, action, 'last.tres')
    plan = preview(client, project, action)
    after = plan['diffs'][0]['after']
    uid, = re.findall(r'uid="(uid://[a-z0-9]+)"', after.splitlines()[0])
    assert 'path="res://next.tres"' in after and 'next_pass = ExtResource(' in after
    receipt = apply(client, project, plan)
    followup = edit('base.tres', dict(op='set_property', target=[], property='roughness',
                                      value=dict(type='float', value=0.5)))
    stale(client, project, followup, 'next.tres')
    second = preview(client, project, followup)
    assert uid in second['diffs'][0]['after'].splitlines()[0]
    undo(client, project, receipt, before)


def test_animation_track_path_is_a_node_path_and_key_resources_are_guarded(mcp):
    client, project = mcp
    (project / 'anim.tres').write_bytes(resource('Animation', 'cynt44'))
    (project / 'material.tres').write_bytes(resource('StandardMaterial3D'))
    before = physical(project)
    track = dict(op='animation_add_value_track', path='Mesh:material_override',
                 keys=[dict(time=0, value=reference('material.tres'))])
    action = edit('anim.tres', track)
    action['operations'].append(dict(track, path='A:visible', keys=[dict(time=0, value=dict(type='bool', value=True))]))
    stale(client, project, action, 'material.tres')
    plan = preview(client, project, action)
    after = plan['diffs'][0]['after']
    assert 'NodePath("Mesh:material_override")' in after and 'NodePath("A:visible")' in after
    assert 'path="res://material.tres"' in after and '"values": [ExtResource(' in after
    receipt = apply(client, project, plan)
    more = edit('anim.tres', dict(track, path='Rig/Mesh:material_override'))
    assert 'NodePath("Rig/Mesh:material_override")' in preview(client, project, more)['diffs'][0]['after']
    undo(client, project, receipt, before)


def test_create_scene_requires_the_material_approved_at_preview(mcp):
    client, project = mcp
    (project / 'material.tres').write_bytes(resource('StandardMaterial3D'))
    action = dict(action='create_scene', scene='res://mesh.tscn', root=dict(name='Mesh', type='MeshInstance3D'),
                  operations=[dict(op='set_node_property', node='.', property='material_override',
                                   value=reference('material.tres'))])
    before = physical(project)
    stale(client, project, action, 'material.tres')
    receipt = apply(client, project, preview(client, project, action))
    # A later edit still loads the material, even if the operation only changes a scalar.
    followup = dict(action='edit_scene', scene=action['scene'], operations=[dict(
        op='set_node_property', node='.', property='visible', value=dict(type='bool', value=False))])
    stale(client, project, followup, 'material.tres')
    undo(client, project, receipt, before)


def test_declared_invalid_uid_is_not_replaced_as_if_absent(mcp):
    client, project = mcp
    (project / 'base.tres').write_bytes(resource('StandardMaterial3D', '<invalid>'))
    before = physical(project)
    action = edit('base.tres', dict(op='set_property', target=[], property='roughness',
                                   value=dict(type='float', value=0.5)))
    refused = call(client, 'assistant_plan', action=action)
    assert refused.get('kind') == 'invalid_input' and physical(project) == before


def test_mixed_step_explains_its_own_limit_before_launch(mcp):
    client, project = mcp
    (project / 'scene.tscn').write_bytes(b'[gd_scene format=3]\n\n[node name="Scene" type="Control"]\n')
    before = physical(project)
    step = dict(action='edit_scene', scene='res://scene.tscn', operations=[
        dict(op='add_node', type='Control', parent='.', name='Editor%02d' % index)
        for index in range(65)])
    preview = ok(client, 'assistant_plan', action=dict(action='plan', steps=[step]))
    assert preview['batch']['index'] == 1 and preview['batch']['total'] == 2
    assert len(preview['batch']['stages'][0]['step']['operations']) == 64
    assert len(preview['batch']['stages'][1]['step']['operations']) == 1
    assert physical(project) == before
