"""Wide canvases do not widen approval, immutable/local masks or source authority."""
import copy
from pathlib import Path
import pytest
from python.runtime.bootstrap import build_agent
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_ai import call
from tests.py.integration.test_graphics_wide_canvas import drawing, saved, PLAN, LEFT, BLUE, RED


@pytest.mark.parametrize('local', [False, True])
def test_right_edge_masks_refuse_atomic_escapes_and_preserve_partial_inspection_on_restart(tmp_path, local):
    with drawing(tmp_path, source=True) as (agent, ports, identity):
        edit = dict(editable_runs=[[63, 126, 127 if local else 126]], feedback='Keep the original right-edge source pixel.')
        created = call(agent, identity, 'draft_create', 'create', plan=dict(copy.deepcopy(PLAN), edit=edit))
        good = dict(op='paint', points=[[126, 63]], color=BLUE, size=1)
        shaped = call(agent, identity, 'draft_batch', 'shape', expected_revision=created['revision'], operations=[good])
        call(agent, identity, 'draft_preview', 'partial', query=LEFT)
        before = saved(ports, identity); state = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        optional = dict(query=dict(editable_runs=[[63, 126, 126]])) if local else {}
        arguments = dict(expected_revision=shaped['revision'], operations=[dict(good, color=RED), dict(good, points=[[127, 63]])], **optional)
        refused = call(agent, identity, 'draft_batch', 'escape', ok=False, **arguments)
        assert refused['kind'] == 'denied'
        details = refused['details']; assert details['reason'] == ('local_edit_escaped' if local else 'protected_pixels_changed')
        prefix = 'outside' if local else 'protected_change'
        assert details[prefix+'_count'] == 1 and details[prefix+'_bounds'] == [127, 63, 128, 64]
        assert details[prefix+'_sample'] == [[127, 63]] and details['atomic'] and details['draft_unchanged']
        assert details['current_revision'] == shaped['revision'] and saved(ports, identity) == before
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        assert call(resumed, identity, 'draft_batch', 'escape', ok=False, **arguments) == refused
        assert ports['graphics_drafts'].load('draft_test') == state and len(state['seen']) == 4096
        read = call(resumed, identity, 'draft_read', 'read', query=dict(include_region_runs=True))
        assert read['edit']['editable_runs'] == edit['editable_runs'] and read['edit']['protected_pixels_unchanged']
        assert read['region_runs'] == {} and read['region_runs_revision'] == shaped['revision']
        assert saved(ports, identity)[1] == before[1]


@pytest.mark.parametrize('operation', [
    dict(op='paint', layer='layer_1', points=[[127, 63]], color=BLUE, size=1),
    dict(op='svg', source='<svg/>'), dict(op='resize', width=256, height=256),
])
def test_wide_dimensions_do_not_enable_foreign_layers_svg_or_resizing(tmp_path, operation):
    with drawing(tmp_path, source=True) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_preview', 'partial', query=LEFT)
        before = saved(ports, identity)
        failed = call(agent, identity, 'draft_batch', 'forbidden', ok=False, expected_revision=created['revision'], operations=[
            dict(op='paint', points=[[126, 63]], color=BLUE, size=1), operation])
        assert failed['kind'] == 'invalid_input' and saved(ports, identity) == before
        assert len(ports['graphics_drafts'].load('draft_test')['seen']) == 4096


def test_wide_private_drafts_do_not_restore_approval_or_change_working_source(tmp_path):
    with drawing(tmp_path, source=True) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_preview', 'partial', query=LEFT)
        before = saved(ports, identity)
    assert call(agent, identity, 'draft_read', 'outside', ok=False)['kind'] in ('unavailable', 'denied')
    resumed, new_ports = assembled(tmp_path)
    assert call(resumed, identity, 'draft_read', 'restart', ok=False)['kind'] in ('unavailable', 'denied')
    assert saved(new_ports, identity) == before
    assert sorted(p.name for p in (tmp_path/'project').iterdir()) == ['project.godot']


def test_wide_batch_uses_existing_intent_recovery_and_exact_receipt(tmp_path, monkeypatch):
    with drawing(tmp_path, source=True) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create', plan=PLAN)
        call(agent, identity, 'draft_preview', 'partial', query=LEFT)
        before = saved(ports, identity); store = ports['graphics_store']; original = store._atomic
        path = ports['graphics_drafts']._path('draft_test'); intent = Path(path[:-5]+'.intent')
        def interrupted(target, payload):
            if target == path:
                assert intent.is_file() and Path(path).read_bytes() == before[0]
                raise OSError('Synthetic interruption after wide private intent')
            return original(target, payload)
        monkeypatch.setattr(store, '_atomic', interrupted)
        arguments = dict(expected_revision=created['revision'], operations=[dict(op='paint', points=[[127, 63]], color=BLUE, size=1)])
        error = call(agent, identity, 'draft_batch', 'recover', ok=False, **arguments)
        assert error['kind'] == 'internal' and saved(ports, identity) == before and intent.is_file()
        monkeypatch.setattr(store, '_atomic', original)
        recovered = ports['graphics_drafts'].load('draft_test')
        assert not intent.exists() and recovered['workflow']['document']['revision'] == created['revision']+1
        assert recovered['seen_revision'] == created['revision'] and len(recovered['seen']) == 4096
        resumed = build_agent(str(tmp_path/'project'), 'test', ports=ports)
        after = saved(ports, identity)
        assert call(resumed, identity, 'draft_batch', 'recover', **arguments) == recovered['receipts']['recover']['result']
        assert saved(ports, identity) == after and after[1] == before[1]
        assert call(resumed, identity, 'draft_advance', 'unseen', ok=False,
                    expected_revision=created['revision']+1)['kind'] == 'denied'
