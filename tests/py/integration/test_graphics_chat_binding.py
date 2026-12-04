"""Native chat binding preserves artwork but invalidates old AI identities."""
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_modeling_workspace import assembled


def test_bind_chat_keeps_pixels_history_and_rejects_old_identity(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Art', width=4, height=4)['identity']
    invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='paint',
           operations=[dict(op='paint', layer='layer_1', points=[[0, 0]], color=[255, 0, 0, 255], size=1)])
    before = invoke(agent, ports, action='read', identity=identity)
    bound = invoke(agent, ports, action='bind_chat', identity=identity, expected_revision=1, request_id='bind', chat_id='chat2')
    assert bound['identity']['chat_id'] == 'chat2' and bound['identity']['session_id'] != identity['session_id']
    assert bound['can_undo'] and bound['dirty'] and bound['revision'] == 1
    assert invoke(agent, ports, action='read', identity=bound['identity']) == before
    with ports['graphics_manual'].grant(): answer = agent.call('graphics_workspace', dict(action='state', identity=identity))
    assert answer['kind'] == 'conflict'
