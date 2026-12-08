"""Animation MCP uses its own connection, lease, consent and image payloads."""
import copy
import json
from base64 import b64decode

from python.channels.mcp.server import McpServer
from python.formats.png import decode
from python.runtime.mcp_services import animation_bridge
from tests.py.integration.test_modeling_workspace import assembled


def rpc(server, method, **params):
    result = server.handle(dict(jsonrpc='2.0', id=1, method=method, params=params))
    assert 'result' in result, result
    return result['result']


def animation_call(agent, ports, **args):
    with ports['animation_manual'].grant():
        result = agent.call('graphics_animation', args)
    assert result['ok'], result
    return result['result']


def test_animation_mcp_resource_and_preview_image_are_scoped(tmp_path):
    agent, ports = assembled(tmp_path)
    bridge = animation_bridge(agent, ports)
    server = McpServer(agent, animation=bridge)
    rpc(server, 'initialize', clientInfo=dict(name='Synthetic animation MCP'))
    try:
        resource = bridge.resource()
        connection = resource['connection_id']
        assert resource['consent'] == 'not_requested'
        identity = animation_call(agent, ports, action='new', request_id='new', chat_id='artist',
                                   name='Sonic', width=4, height=4)['identity']
        prepared = animation_call(agent, ports, action='mcp_prepare', identity=identity,
                                  expected_revision=0, request_id='prepare', connection_id=connection)
        animation_call(agent, ports, action='mcp_decision', identity=identity,
                       connection_id=connection, ticket_id=prepared['scope']['ticket_id'], approved=True)
        draft_id = bridge.resource()['scope']['draft_id']
        base = dict(identity=identity, draft_id=draft_id)
        create = dict(command='draft_create', request_id='create', plan=dict(
            loop=True, frames=[dict(id='frame_1', name='Idle', duration_ms=100)]), **base)
        assert not rpc(server, 'tools/call', name='graphics_animation_ai', arguments=create)['isError']
        batch = dict(command='draft_batch', request_id='paint', expected_revision=0, operations=[
            dict(op='frame_edit', frame='frame_1', operations=[
                dict(op='runs', layer='layer_1', runs=[[1, 1, 2]], color=[0, 120, 255, 255])])], **base)
        assert not rpc(server, 'tools/call', name='graphics_animation_ai', arguments=batch)['isError']
        saved = copy.deepcopy(ports['animation_drafts'].load(draft_id))
        replay = rpc(server, 'tools/call', name='graphics_animation_ai', arguments=batch)
        assert not replay['isError']
        changed_batch = copy.deepcopy(batch)
        changed_batch['operations'][0]['operations'][0]['color'] = [255, 80, 0, 255]
        conflict = rpc(server, 'tools/call', name='graphics_animation_ai', arguments=changed_batch)
        assert conflict['isError'] and json.loads(conflict['content'][0]['text'])['kind'] == 'conflict'
        assert ports['animation_drafts'].load(draft_id) == saved
        preview = dict(command='draft_preview', request_id='preview',
                       query=dict(view='frame', frame='frame_1', scale=1), **base)
        response = rpc(server, 'tools/call', name='graphics_animation_ai', arguments=preview)
        assert [item['type'] for item in response['content']] == ['text', 'image']
        payload = json.loads(response['content'][0]['text'])
        assert payload['result']['inspected_frames'] == ['frame_1']
        width, height, pixels = decode(b64decode(response['content'][1]['data']))
        assert (width, height) == (4, 4)
        assert pixels[(1 * width + 1) * 4:(1 * width + 3) * 4] == bytes([0, 120, 255, 255]) * 2
    finally:
        bridge.close()


def test_animation_mcp_rejects_replay_with_changed_request_and_revokes(tmp_path):
    agent, ports = assembled(tmp_path)
    bridge = animation_bridge(agent, ports)
    bridge.start(dict(name='Synthetic animation MCP'))
    try:
        identity = animation_call(agent, ports, action='new', request_id='new', chat_id='artist',
                                  name='Sonic', width=4, height=4)['identity']
        prepared = animation_call(agent, ports, action='mcp_prepare', identity=identity,
                                  expected_revision=0, request_id='prepare', connection_id=bridge.connection_id)
        repeated = animation_call(agent, ports, action='mcp_prepare', identity=identity,
                                  expected_revision=0, request_id='prepare', connection_id=bridge.connection_id)
        assert repeated == prepared
        other = animation_call(agent, ports, action='new', request_id='other', chat_id='artist',
                               name='Other animation', width=4, height=4)['identity']
        with ports['animation_manual'].grant():
            conflict = agent.call('graphics_animation', dict(action='mcp_prepare', identity=other,
                expected_revision=0, request_id='prepare', connection_id=bridge.connection_id))
        assert not conflict['ok'] and conflict['kind'] == 'conflict'
        assert ports['animation_links'].load(bridge.connection_id)['grant'] == prepared
        with ports['animation_manual'].grant():
            revoked = agent.call('graphics_animation', dict(action='mcp_decision', identity=identity,
                connection_id=bridge.connection_id, ticket_id=prepared['scope']['ticket_id'], approved=False))
        assert revoked['ok'] and revoked['result']['status'] == 'revoked'
        assert bridge.resource()['consent'] == 'revoked'
    finally:
        bridge.close()
