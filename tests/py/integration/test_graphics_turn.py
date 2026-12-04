"""Offline shared browser/API lane, not a live-provider acceptance substitute."""
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_ai import PLAN
from tests.py.integration.test_modeling_turn import Packets
from python.runtime.bootstrap import build_agent


class GraphicsPackets(Packets):
    send_graphics = Packets.send_modeling
    graphics_recipient = Packets.modeling_recipient


def actions(identity):
    count = [0]
    def command(kind, **kw):
        count[0] += 1
        return dict(action='graphics_ai', command=kind, identity=identity, draft_id='draft_test', request_id='r'+str(count[0]), **kw)
    def preview(): return command('draft_preview', query=dict(x=0, y=0, width=4, height=4))
    return [*[dict(action='graphics_skill', command='load', section=s) for s in ('workflow', 'tools', 'review')],
        command('draft_create', plan=PLAN), command('draft_batch', expected_revision=0,
            operations=[dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 0, 255], filled=True)]),
        preview(), command('draft_advance', expected_revision=1), command('draft_batch', expected_revision=2,
            operations=[dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 2]])]),
        preview(), command('draft_advance', expected_revision=3), preview(), command('draft_advance', expected_revision=4),
        preview(), command('draft_advance', expected_revision=5), preview(), command('draft_offer', expected_revision=6)]


def setup(tmp_path):
    agent, ports = assembled(tmp_path)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='AI', width=4, height=4)['identity']
    context = invoke(agent, ports, action='ai_context', identity=identity)
    scope = dict(ticket_id='ticket_test', draft_id='draft_test', context=context, transport='panel',
                 recipient=dict(kind='browser', name='local-test'))
    gateway = GraphicsPackets(identity, scope['recipient'], actions(identity))
    ports['interactive_gateway'] = gateway
    return build_agent(str(tmp_path/'project'), 'test', ports=ports), ports, gateway, scope


def test_staged_shared_lane_applies_once_and_receives_text_pixel_feedback(tmp_path):
    agent, ports, gateway, scope = setup(tmp_path)
    with ports['graphics_ai_authority'].approve(scope):
        answer = agent.call('assistant_turn', dict(text='Synthetic figure', graphics=dict(ticket_id='ticket_test')))
    assert answer['ok'], answer
    assert answer['result']['state'] == 'graphics_applied' and answer['result']['turns_used'] == 16
    assert any('indices' in item[0] and 'STRUCTURED GRAPHICS FEEDBACK' in item[0] for item in gateway.sent)
    assert not any('png_b64' in item[0] for item in gateway.sent)
    assert 'ticket_id' not in gateway.sent[0][1]['system_text']
    cp = ports['graphics_store'].load(scope['context']['identity']['document_id'])
    assert len(cp['session']['undo']) == 1 and cp['session']['document']['revision'] == 1


def test_absent_context_or_late_cancel_never_dispatches(tmp_path):
    agent, ports, gateway, scope = setup(tmp_path)
    args = dict(text='Figure', graphics=dict(ticket_id='ticket_test'))
    assert not agent.call('assistant_turn', args)['ok'] and not gateway.sent
    cancelled = [False]; gateway.after_send = lambda: cancelled.__setitem__(0, True)
    with ports['graphics_ai_authority'].approve(scope, cancelled=lambda: cancelled[0]):
        answer = agent.call('assistant_turn', args)
    assert answer['kind'] == 'conflict' and len(gateway.sent) == 1 and not ports['graphics_drafts'].ids()


def test_incomplete_draft_and_old_ordinary_turn_limits(tmp_path):
    agent, ports, gateway, scope = setup(tmp_path)
    gateway.actions = actions(scope['context']['identity'])[3:4]
    with ports['graphics_ai_authority'].approve(scope):
        answer = agent.call('assistant_turn', dict(text='Figure', max_turns=1, graphics=dict(ticket_id='ticket_test')))
    assert answer['ok'] and answer['result']['state'] == 'graphics_draft'
    assert not ports['graphics_store'].load(scope['context']['identity']['document_id'])['session']['undo']
    answer = agent.call('assistant_turn', dict(text='Ordinary', max_turns=9))
    assert answer['kind'] == 'invalid_input' and len(gateway.sent) == 1
