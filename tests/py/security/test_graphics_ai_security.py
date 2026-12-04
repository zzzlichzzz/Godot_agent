"""Pixel-context scope, bounded MCP commands and durable one-Undo application."""
import pytest
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_ai import PLAN
from python.runtime.mcp_services import graphics_bridge


def test_errors_consume_mcp_budget_and_reused_ids_cannot_change_data(tmp_path):
    agent, ports = assembled(tmp_path); bridge = graphics_bridge(agent, ports); bridge.start(dict(name='Budget test'))
    try:
        identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Synthetic', width=4, height=4)['identity']
        grant = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
                       request_id='prepare', connection_id=bridge.connection_id)
        scope = grant['scope']
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=bridge.connection_id,
               ticket_id=scope['ticket_id'], approved=True)
        args = dict(command='draft_advance', identity=identity, draft_id=scope['draft_id'], request_id='bad', expected_revision=0)
        with bridge.scope():
            assert agent.call('graphics_ai', args)['kind'] == 'not_found'
            assert agent.call('graphics_ai', args)['kind'] == 'not_found'
            assert agent.call('graphics_ai', dict(args, expected_revision=1))['kind'] == 'conflict'
            for number in range(1, 31):
                assert agent.call('graphics_ai', dict(args, request_id='bad'+str(number)))['kind'] == 'not_found'
            assert agent.call('graphics_ai', dict(args, request_id='overflow'))['kind'] == 'unavailable'
            assert agent.call('graphics_ai', dict(command='draft_reject', identity=identity,
                draft_id=scope['draft_id'], request_id='last'))['kind'] == 'not_found'
        assert bridge.resource()['remaining_commands'] == 0
        assert not ports['graphics_drafts'].ids() and not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally: bridge.close()


def test_artwork_file_permission_or_loaded_skill_never_grants_pixel_authority(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Synthetic', width=4, height=4)['identity']
    assert agent.call('graphics_skill', dict(command='load', section='workflow'))['ok']
    args = dict(command='draft_create', identity=identity, draft_id='draw_fake', request_id='create', plan=PLAN)
    with ports['graphics_manual'].grant(): answer = agent.call('graphics_ai', args)
    assert not answer['ok'] and not ports['graphics_drafts'].ids()


@pytest.mark.parametrize('operation', [
    dict(op='region', role='body'), dict(op='region', role=[], runs=[[0,0,0]]),
    dict(op='shade', role='body', runs=[[0,0,0]]), dict(op='shade', role='body', tone='shadow')])
def test_malformed_region_commands_are_input_errors_not_internal_failures(tmp_path, operation):
    from tests.py.integration.test_graphics_ai import drawing, call, PLAN
    with drawing(tmp_path) as (agent, ports, identity):
        call(agent, identity, 'draft_create', 'create', plan=PLAN)
        before=ports['graphics_drafts'].load('draft_test')
        answer=call(agent, identity, 'draft_batch', 'malformed', ok=False, expected_revision=0, operations=[operation])
        assert answer['kind']=='invalid_input'
        assert ports['graphics_drafts'].load('draft_test')==before
