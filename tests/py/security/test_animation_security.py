"""SEC-ANIMATION: separate authority, current coverage, cancellation and one-edit recovery."""
import copy
from contextlib import contextmanager

import pytest

from python.kernel.errors import AppError
from python.runtime.mcp_services import animation_bridge
from tests.py.integration.test_animation_mcp import animation_call
from tests.py.integration.test_modeling_workspace import assembled

FEEDBACK = dict(works='Exact frame previews', friction='None observed in this synthetic case',
                limitations='Not an artistic acceptance test')
PLAN = dict(loop=True, frames=[dict(id='frame_1', name='Start', duration_ms=80),
                              dict(id='frame_2', name='End', duration_ms=140)])


def setup(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = animation_call(agent, ports, action='new', request_id='new', chat_id='artist',
                              name='Authority fixture', width=4, height=4)['identity']
    context = animation_call(agent, ports, action='ai_context', identity=identity)
    return agent, ports, identity, context


@contextmanager
def scope(ports, context, draft='draft', cancelled=lambda: False):
    approved = dict(ticket_id='test-ticket', draft_id=draft, context=context, transport='panel')
    authority = ports['animation_ai_authority']
    with authority.approve(approved, cancelled=cancelled), authority.grant('artist'):
        yield


def ai(agent, identity, command, request, draft='draft', **extra):
    return agent.call('graphics_animation_ai', dict(command=command, identity=identity,
        draft_id=draft, request_id=request, **extra))


def ok(answer):
    assert answer['ok'], answer
    return answer['result']


def create(agent, identity, draft='draft', plan=None):
    return ok(ai(agent, identity, 'draft_create', 'create', draft, plan=plan or PLAN))


def test_manual_and_static_scopes_cannot_grant_animation_or_project_io(tmp_path):
    agent, ports, identity, context = setup(tmp_path)
    denied = agent.call('graphics_animation', dict(action='state', identity=identity))
    assert not denied['ok']
    with ports['graphics_manual'].grant():
        assert not agent.call('graphics_animation', dict(action='state', identity=identity))['ok']
    with ports['animation_manual'].grant():
        assert not ai(agent, identity, 'draft_create', 'create', plan=PLAN)['ok']
    with scope(ports, context):
        create(agent, identity)
        assert not agent.call('graphics_animation', dict(action='publish_prepare', identity=identity,
            expected_revision=0, request_id='save', path='res://forbidden.gaanimation.json'))['ok']
    assert not (tmp_path / 'project' / 'forbidden.gaanimation.json').exists()
    assert ports['graphics_store'].ids() == []
    assert ports['modeling_store'].ids() == []


def test_current_exact_frames_required_onion_is_not_coverage_and_one_undo(tmp_path):
    agent, ports, identity, context = setup(tmp_path)
    source = copy.deepcopy(ports['animation_store'].load(identity['document_id']))
    with scope(ports, context):
        create(agent, identity)
        ok(ai(agent, identity, 'draft_preview', 'onion', query=dict(view='onion', frame='frame_1', scale=1)))
        assert ai(agent, identity, 'draft_offer', 'unseen', expected_revision=0, feedback=FEEDBACK)['kind'] == 'denied'
        ok(ai(agent, identity, 'draft_preview', 'sheet', query=dict(view='sheet', scale=1)))
        ok(ai(agent, identity, 'draft_batch', 'edit', expected_revision=0, operations=[
            dict(op='frame_edit', frame='frame_2', operations=[
                dict(op='runs', layer='layer_1', runs=[[2, 1, 2]], color=[20, 80, 240, 255])])]))
        assert ai(agent, identity, 'draft_offer', 'old-preview', expected_revision=1, feedback=FEEDBACK)['kind'] == 'denied'
        assert ports['animation_store'].load(identity['document_id']) == source
        ok(ai(agent, identity, 'draft_preview', 'current-sheet', query=dict(view='sheet', scale=1)))
        offered = ok(ai(agent, identity, 'draft_offer', 'offer', expected_revision=1, feedback=FEEDBACK))
        assert offered['applied'] and offered['working_revision'] == 1
        stored = copy.deepcopy(ports['animation_store'].load(identity['document_id']))
        assert ok(ai(agent, identity, 'draft_offer', 'offer', expected_revision=1, feedback=FEEDBACK)) == offered
        assert ports['animation_store'].load(identity['document_id']) == stored
    undone = animation_call(agent, ports, action='undo', identity=identity, expected_revision=1, request_id='undo')
    assert undone['revision'] == 2
    doc = ports['animation_store'].load(identity['document_id'])['session']['document']
    assert doc == dict(source['session']['document'], revision=2)


def test_late_cancellation_never_persists_batch(tmp_path, monkeypatch):
    agent, ports, identity, context = setup(tmp_path)
    cancelled = [False]
    with scope(ports, context, cancelled=lambda: cancelled[0]):
        create(agent, identity)
        before = copy.deepcopy(ports['animation_drafts'].load('draft'))
        from python.modules.graphics.animation import ai as owner
        real = owner.apply_batch

        def cancel_after_validation(*args):
            result = real(*args)
            cancelled[0] = True
            return result

        monkeypatch.setattr(owner, 'apply_batch', cancel_after_validation)
        result = ai(agent, identity, 'draft_batch', 'late', expected_revision=0,
                    operations=[dict(op='frame_set', frame='frame_1', changes=dict(name='Late'))])
        assert not result['ok'] and result['kind'] == 'conflict'
        assert ports['animation_drafts'].load('draft') == before
    assert ports['animation_store'].load(identity['document_id'])['session']['document']['revision'] == 0


def test_interrupted_offer_recovers_only_the_matching_history_receipt(tmp_path, monkeypatch):
    agent, ports, identity, context = setup(tmp_path)
    with scope(ports, context):
        create(agent, identity)
        ok(ai(agent, identity, 'draft_preview', 'sheet', query=dict(view='sheet', scale=1)))
        real = ports['animation_drafts'].save

        def interrupt(*args):
            if args[-1]['status'] == 'accepted':
                raise AppError('unavailable', 'Synthetic failure after working WAL, before draft WAL')
            return real(*args)

        monkeypatch.setattr(ports['animation_drafts'], 'save', interrupt)
        assert not ai(agent, identity, 'draft_offer', 'offer', expected_revision=0, feedback=FEEDBACK)['ok']
        after = copy.deepcopy(ports['animation_store'].load(identity['document_id']))
        assert after['session']['document']['revision'] == 1 and len(after['session']['undo']) == 1
        monkeypatch.setattr(ports['animation_drafts'], 'save', real)
        changed = ai(agent, identity, 'draft_offer', 'other-offer', expected_revision=0, feedback=FEEDBACK)
        assert not changed['ok'] and changed['kind'] == 'conflict'
        recovered = ok(ai(agent, identity, 'draft_offer', 'offer', expected_revision=0, feedback=FEEDBACK))
        assert recovered['recovered'] and recovered['working_revision'] == 1
        assert ports['animation_store'].load(identity['document_id']) == after


def test_active_draft_limit_and_reads_reserve_final_command(tmp_path):
    agent, ports, identity, context = setup(tmp_path)
    for draft in ('first', 'second'):
        with scope(ports, context, draft): create(agent, identity, draft)
    with scope(ports, context, 'third'):
        assert ai(agent, identity, 'draft_create', 'create', 'third', plan=PLAN)['kind'] == 'unavailable'
    with scope(ports, context, 'first'):
        for index in range(30): ok(ai(agent, identity, 'draft_read', 'read_%d' % index, 'first'))
        before = copy.deepcopy(ports['animation_drafts'].load('first'))
        result = ai(agent, identity, 'draft_read', 'no_terminal_slot', 'first')
        assert not result['ok'] and result['kind'] == 'unavailable'
        assert ports['animation_drafts'].load('first') == before
        assert ok(ai(agent, identity, 'draft_reject', 'reject', 'first', feedback=FEEDBACK))['status'] == 'rejected'


@pytest.mark.parametrize('cause', ['expired', 'revoked', 'disconnect'])
def test_mcp_scope_cannot_survive_expiry_revoke_or_disconnect(tmp_path, cause):
    agent, ports, identity, _ = setup(tmp_path)
    bridge = animation_bridge(agent, ports); bridge.start(dict(name='Synthetic lease'))
    try:
        prepared = animation_call(agent, ports, action='mcp_prepare', identity=identity,
            expected_revision=0, request_id='prepare', connection_id=bridge.connection_id)
        animation_call(agent, ports, action='mcp_decision', identity=identity,
            connection_id=bridge.connection_id, ticket_id=prepared['scope']['ticket_id'], approved=True)
        with bridge.scope():
            links = ports['animation_links']
            row = links.load(bridge.connection_id); digest = ports['animation_store'].digest(row)
            if cause == 'expired': row['grant']['expires_at'] = row['grant']['approved_at']
            elif cause == 'revoked': row['grant']['status'] = 'revoked'
            else: row['status'] = 'closed'
            with ports['animation_store'].locked(): links.save(bridge.connection_id, digest, row)
            result = ai(agent, identity, 'draft_create', 'create', prepared['scope']['draft_id'], plan=PLAN)
            assert not result['ok'] and result['kind'] == 'denied'
            assert ports['animation_drafts'].ids() == []
    finally: bridge.close()


def test_mcp_lease_is_rechecked_after_validation_before_draft_persistence(tmp_path, monkeypatch):
    agent, ports, identity, _ = setup(tmp_path)
    bridge = animation_bridge(agent, ports); bridge.start(dict(name='Synthetic late expiry'))
    try:
        prepared = animation_call(agent, ports, action='mcp_prepare', identity=identity,
            expected_revision=0, request_id='prepare', connection_id=bridge.connection_id)
        animation_call(agent, ports, action='mcp_decision', identity=identity,
            connection_id=bridge.connection_id, ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = prepared['scope']['draft_id']
        with bridge.scope():
            create(agent, identity, draft_id)
            before = copy.deepcopy(ports['animation_drafts'].load(draft_id))
            from python.modules.graphics.animation import ai as owner
            real = owner.apply_batch

            def expire_after_validation(*args):
                result = real(*args)
                links = ports['animation_links']
                row = links.load(bridge.connection_id); digest = ports['animation_store'].digest(row)
                row['grant']['expires_at'] = row['grant']['approved_at']
                links.save(bridge.connection_id, digest, row)
                return result

            monkeypatch.setattr(owner, 'apply_batch', expire_after_validation)
            result = ai(agent, identity, 'draft_batch', 'late', draft_id, expected_revision=0,
                        operations=[dict(op='frame_set', frame='frame_1', changes=dict(name='Late'))])
            assert not result['ok'] and result['kind'] == 'denied'
            assert ports['animation_drafts'].load(draft_id) == before
    finally: bridge.close()
