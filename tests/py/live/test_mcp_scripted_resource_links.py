"""Real serialization of a neighbour beside a saved instance with a scripted .tres."""
import os
import re

import pytest

from python.runtime.bootstrap import build_agent, default_ports
from tests.py.editor_t1.test_structural_overlay import BASE, action as material_edit
from tests.py.live.test_mcp_feedback import call, mcp, ok, physical
from tests.py.live.test_mcp_inherited_links import _stale
from tests.py.live.test_mcp_scene_composition import SCENE, _apply, _edit, _links, _undo
from tests.py.live.test_mcp_scene_ports import HUD
from tests.py.live.test_scene_uids_and_policy_live import _find_godot
from tests.py.scripted_catalog import CATALOG, UID, WORLD, setup_world
from tests.py.transfer_t1.test_write import ok as agent_ok


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_sibling_preserves_scalar_and_guards_scripted_dependency(mcp):
    client, project = mcp
    marker = setup_world(project)
    before = physical(project)
    for action in (
        dict(action='edit_resource', resource='res://' + CATALOG, operations=[dict(
            op='set_property', target=[], property='roughness', value=dict(type='float', value=0.5))]),
        dict(action='edit_scene', scene='res://' + WORLD, operations=[HUD]),
        dict(action='edit_scene', scene=SCENE, operations=[dict(HUD, parent='World')]),
    ):
        error = call(client, 'assistant_plan', action=action)
        assert error['kind'] == 'denied' and 'plan_id' not in error
        assert error['details'] == dict(isolation_reason='scripted_resource', source='res://' + CATALOG, line=1)
        assert physical(project) == before and not marker.exists()

    preview = _edit(client, HUD)
    assert physical(project) == before and not marker.exists()
    assert ok(client, 'assistant_confirm', plan_id=preview['plan_id'], digest=preview['digest'],
              approved=False)['state'] == 'REJECTED'
    assert physical(project) == before
    for path in (CATALOG, 'catalog.gd'):
        _stale(client, project, _edit(client, HUD), path)
        assert not marker.exists()

    plan = _edit(client, HUD)
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'conflict'
    assert physical(project) == saved
    repeat = _edit(client, dict(HUD, name='Second'), dict(HUD, name='Third'))
    for step in (plan, repeat):
        text = step['diffs'][0]['after']
        assert _links(text) == {'World': (UID, 'res://' + WORLD)}
        assert re.search(r'^\[node name="World" parent="\." unique_id=112900 instance=[^\n]+\]\nradius = 12$', text, re.M)
        assert 'name="Overlay"' in text and 'catalog' not in text and 'world.gd' not in text
    assert all(f'name="{name}"' in repeat['diffs'][0]['after'] for name in ('Second', 'Third'))
    second = _apply(client, project, repeat, saved)
    _undo(client, project, repeat, second, saved)
    target = project / 'assembly.tscn'
    target.write_bytes(saved[target.name] + b'; changed by author\n')
    changed = physical(project)
    assert call(client, 'assistant_rollback', plan_id=plan['plan_id'],
                entry_id=receipt['entry_id'])['kind'] == 'conflict'
    assert physical(project) == changed
    target.write_bytes(saved[target.name])
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


@pytest.mark.needs_live
@pytest.mark.parametrize('target', ['assembly.tscn', 'material.tres'])
def test_restart_after_write_before_receipt(tmp_path, monkeypatch, target):
    engine = os.environ.get('GODOT_AGENT_GODOT_BIN') or _find_godot()
    if not engine:
        pytest.skip('Godot editor required')
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', engine)
    project, state = tmp_path / 'game', tmp_path / 'state'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    marker = setup_world(project)
    (project / 'material.tres').write_bytes(BASE)
    before = physical(project)
    ports = default_ports(project, 'cli', state)
    agent = build_agent(project, 'cli', ports=ports, state_dir=state)
    action = material_edit() if target == 'material.tres' else dict(action='edit_scene', scene=SCENE, operations=[HUD])
    plan = agent_ok(agent, 'assistant_plan', dict(action=action))
    assert physical(project) == before
    plan_id = plan['plan_id']
    confirmation = dict(plan_id=plan_id, digest=plan['digest'], approved=True)
    write = ports['writer'].write_raw

    class Interrupted(BaseException):
        pass

    def interrupt(rel, data):
        entries = ports['journal'].read(plan_id)
        assert [row['state'] for row in entries] == ['PREPARED', 'USER_CONFIRMED', 'APPLYING', 'EFFECT_INTENT']
        assert entries[-1]['target'] == 'res://' + target and entries[-1]['undo_token']
        assert rel == target and physical(project) == before
        write(rel, data)
        raise Interrupted

    monkeypatch.setattr(ports['writer'], 'write_raw', interrupt)
    with pytest.raises(Interrupted):
        agent.call('assistant_confirm', confirmation)
    assert physical(project) == {**before, target: plan['diffs'][0]['after'].encode()}
    assert ports['journal'].read(plan_id)[-1]['state'] == 'EFFECT_INTENT'
    restarted = build_agent(project, 'cli', state_dir=state)
    last = ports['journal'].read(plan_id)[-1]
    assert last['state'] == 'ROLLED_BACK' and last['reason'] == 'recovery'
    assert restarted.call('assistant_confirm', confirmation)['kind'] == 'conflict'
    assert physical(project) == before and not marker.exists()
