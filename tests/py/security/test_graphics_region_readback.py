"""Optional private mask metadata never grants consent or a foreign draft read."""
import copy
import json
from tests.py.integration.test_graphics_ai import drawing, call, preview, PLAN


def test_mask_query_cannot_widen_recipient_or_read_foreign_draft_and_expires_with_scope(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        secret = 'private_role_marker'
        plan = dict(PLAN, roles={secret: PLAN['roles']['body']})
        call(agent, identity, 'draft_create', 'create', plan=plan)
        original = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        for other_id, draft in ((dict(identity, chat_id='foreign_chat'), 'draft_test'),
                                (identity, 'foreign_draft')):
            refused = agent.call('graphics_ai', dict(command='draft_read', identity=other_id,
                draft_id=draft, request_id='foreign-read', query=dict(include_region_runs=True)))
            assert not refused['ok'] and 'result' not in refused
            assert secret not in json.dumps(refused)
        assert ports['graphics_drafts'].load('draft_test') == original
        allowed = call(agent, identity, 'draft_read', 'own-read', query=dict(include_region_runs=True))
        assert allowed['region_runs'] == {}
        current = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
    refused = agent.call('graphics_ai', dict(command='draft_read', identity=identity,
        draft_id='draft_test', request_id='expired-read', query=dict(include_region_runs=True)))
    assert not refused['ok'] and 'result' not in refused and secret not in json.dumps(refused)
    assert ports['graphics_drafts'].load('draft_test') == current


def test_populated_cached_masks_cannot_replay_to_a_replaced_approved_recipient(tmp_path):
    with drawing(tmp_path) as (agent, ports, identity):
        private_role = 'private_role_cached_marker'
        plan = dict(PLAN, roles={private_role: PLAN['roles']['body']})
        call(agent, identity, 'draft_create', 'create', plan=plan)
        call(agent, identity, 'draft_batch', 'shape', expected_revision=0,
             operations=[dict(op='rectangle', rect=[0, 1, 4, 1], color=[0, 0, 0, 255], filled=True)])
        preview(agent, identity, 'shape-view')
        call(agent, identity, 'draft_advance', 'flats', expected_revision=1)
        call(agent, identity, 'draft_batch', 'assign', expected_revision=2,
             operations=[dict(op='region', role=private_role, runs=[[1, 0, 3]])])
        cached = call(agent, identity, 'draft_read', 'cached-mask', query=dict(include_region_runs=True))
        assert cached['region_runs'] == {private_role: [[1, 0, 3]]}
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test'))
        working = copy.deepcopy(ports['graphics_store'].load(identity['document_id']))
        authority = ports['graphics_ai_authority']
        replacement = copy.deepcopy(authority.require(identity['chat_id']))
        replacement['recipient'] = dict(kind='browser', name='different-approved-recipient')
        # Trusted fixture-only approval replacement; identity, draft and request stay exact.
        with authority.approve(replacement), authority.grant(identity['chat_id']):
            denied = call(agent, identity, 'draft_read', 'cached-mask', ok=False,
                          query=dict(include_region_runs=True))
        assert denied['kind'] == 'denied' and 'result' not in denied
        assert private_role not in json.dumps(denied) and 'region_runs' not in json.dumps(denied)
        assert ports['graphics_drafts'].load('draft_test') == before
        assert ports['graphics_store'].load(identity['document_id']) == working
        assert call(agent, identity, 'draft_read', 'cached-mask', query=dict(include_region_runs=True)) == cached
        assert ports['graphics_drafts'].load('draft_test') == before
