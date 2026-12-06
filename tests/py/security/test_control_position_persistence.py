"""Only a native, persistable Control.position alias may bypass STORAGE."""
import pytest

from tests.py.panel_tf.test_control_scene_position import set_property
from tests.py.transfer_t1.test_write import client, ok, physical


ANCHORED = '''[gd_scene format=3]

[node name="Root" type="Node2D"]

[node name="Panel" type="Control" parent="."]
offset_right = 400.0
offset_bottom = 300.0

[node name="Box" type="ColorRect" parent="Panel"]
anchor_left = 0.5
anchor_top = 0.5
anchor_right = 0.5
anchor_bottom = 0.5
offset_left = -10.0
offset_top = -5.0
offset_right = 50.0
offset_bottom = 15.0
'''


def test_control_edit_preserves_size_consent_conflicts_and_exact_rollback(client):
    agent, project, _ = client
    target = project/'anchored.tscn'
    source = ANCHORED.replace('= 0.5', '= 0.0').encode()
    target.write_bytes(source)
    before = physical(project)
    action = dict(action='edit_scene', scene='res://anchored.tscn', operations=[
        set_property('Panel/Box', 'position', 'Vector2', [24, 18])])
    plan = ok(agent, 'assistant_plan', {'action': action})
    after = plan['diffs'][0]['after']
    for name, number in [('left', 24), ('top', 18), ('right', 84), ('bottom', 38)]:
        assert f'offset_{name} = {number}.0' in after, after
    assert physical(project) == before
    args = dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    assert not agent.call('write_apply', {key:args[key] for key in ('plan_id','digest')})['ok']
    target.write_bytes(source+b'\n; independent later edit\n')
    changed = physical(project)
    stale = agent.call('assistant_confirm', args)
    assert not stale['ok'] and stale['kind'] == 'stale_plan' and physical(project) == changed
    target.write_bytes(source)
    plan = ok(agent, 'assistant_plan', {'action': action})
    receipt = ok(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert target.read_text('utf-8') == plan['diffs'][0]['after']
    rolled = ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert rolled['state'] == 'ROLLED_BACK' and physical(project) == before


@pytest.mark.parametrize('source', [ANCHORED, ANCHORED.replace('= 0.5', '= 0.0').replace('type="Control"', 'type="HBoxContainer"')])
def test_layout_dependent_position_is_refused_instead_of_claiming_detached_coordinates(client, source):
    agent, project, state = client
    (project/'layout.tscn').write_bytes(source.encode())
    before = physical(project)
    action = dict(action='edit_scene', scene='res://layout.tscn', operations=[
        set_property('Panel/Box', 'position', 'Vector2', [24,18])])
    result = agent.call('assistant_plan', {'action':action})
    assert not result['ok'], result
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


def test_later_layout_change_cannot_bypass_position_persistence_check(client):
    agent, project, state = client
    (project/'layout.tscn').write_bytes(ANCHORED.replace('= 0.5', '= 0.0').encode())
    before = physical(project)
    action = dict(action='edit_scene', scene='res://layout.tscn', operations=[
        set_property('Panel/Box', 'position', 'Vector2', [24,18]),
        set_property('Panel/Box', 'anchor_left', 'float', 0.5)])
    result = agent.call('assistant_plan', {'action':action})
    assert not result['ok'], result
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))


@pytest.mark.parametrize('name,kind,value', [
    ('position', 'float', 24.0), ('global_position', 'Vector2', [24,18]),
    ('not_a_native_property', 'Vector2', [24,18]), ('owner', 'String', 'res://other.tscn'),
    ('script', 'String', 'res://untrusted.gd')])
def test_position_alias_does_not_admit_wrong_types_or_other_nonstorage_properties(client, name, kind, value):
    agent, project, state = client
    before = physical(project)
    action = dict(action='create_scene', scene='res://refused.tscn', root=dict(name='UI',type='Control'),
                  operations=[set_property('.',name,kind,value)])
    result = agent.call('assistant_plan', {'action':action})
    assert not result['ok'], result
    assert physical(project) == before and not list(state.rglob('plan_*.jsonl'))
