"""Offline provider packets through the real registry; not live provider acceptance."""
from copy import deepcopy
import json
import pytest
from .test_modeling_ai import assembled_ai,approved_scope
from python.runtime.bootstrap import build_agent
from python.kernel.errors import AppError


class Packets:
    def __init__(self,identity,recipient,actions):
        self.identity,self.recipient,self.actions=identity,recipient,list(actions)
        self.sent=[];self.after_send=lambda:None
    def selected_chat_id(self):return self.identity['chat_id']
    def current_chat_id(self):return self.identity['chat_id']
    def clear_read_batch(self):pass
    def send_modeling(self,text,*,system_text,check_cancelled):
        assert not check_cancelled()
        return self.send(text,system_text=system_text)
    def modeling_recipient(self,cid):
        if cid!=self.identity['chat_id']:raise AppError('conflict','Chat changed')
        return deepcopy(self.recipient)
    def send(self,text,**kwargs):
        self.sent.append((text,kwargs))
        action=self.actions.pop(0);self.after_send()
        return dict(action=action,raw='```agent_action\n'+json.dumps(action)+'\n```',
                    text='',finish_reason='stop',done=True,parse_error=None)


def setup_turn(tmp_path,actions):
    agent,ports=assembled_ai(tmp_path)
    with ports['modeling_manual'].grant():
        made=agent.call('modeling_workspace',dict(action='new',request_id='new',chat_id='chat',name='AI'))
    identity=made['result']['identity'];scope=approved_scope(agent,ports,identity)
    actions=actions(identity)
    gateway=Packets(identity,scope['recipient'],actions)
    ports['interactive_gateway']=gateway
    agent=build_agent(str(tmp_path/'project'),'test',ports=ports)
    return agent,ports,gateway,scope


def commands(identity):
    def action(command,**kw):return dict(action='modeling_ai',command=command,identity=identity,
        draft_id='proposal',request_id=command,**kw)
    return [dict(action='modeling_skill',command='load',sections=['rules','schema','feedback','limits']),
        action('draft_create',expected_revision=0),
        action('draft_batch',expected_revision=0,operations=[dict(op='add',id='box',type='box')]),
        action('draft_diagnostics'),action('draft_offer')]


def test_progressive_multi_step_turn_applies_only_explicit_finished_offer(tmp_path):
    agent,ports,gateway,scope=setup_turn(tmp_path,commands)
    with ports['modeling_ai_authority'].approve(scope):
        out=agent.call('assistant_turn',dict(text='Сундук',modeling=dict(ticket_id=scope['ticket_id'])))
    assert out['ok'],out
    assert out['result']['state']=='modeling_applied' and out['result']['turns_used']==5
    assert 'STRUCTURED TOOL FEEDBACK' in gateway.sent[-1][0]
    assert 'ticket_id' not in gateway.sent[0][1]['system_text']
    before=ports['modeling_store'].load(scope['context']['identity']['model_id'])
    assert [e['id'] for e in before['session']['document']['elements']]==['box']
    assert len(before['session']['undo'])==1
    sessions=ports['modeling_sessions'].compose(ports['modeling_core'])
    assert sessions.restore(ports['modeling_drafts'].load('proposal')['checkpoint']).document['revision']==1


def test_raw_context_and_missing_consent_never_send(tmp_path):
    agent,ports,gateway,scope=setup_turn(tmp_path,commands)
    out=agent.call('assistant_turn',dict(text='Сундук',modeling=dict(ticket_id=scope['ticket_id'])))
    assert out['kind']=='denied' and not gateway.sent
    out=agent.call('assistant_turn',dict(text='Сундук',modeling=dict(identity=scope['context']['identity'])))
    assert out['kind']=='invalid_input' and not gateway.sent


@pytest.mark.parametrize('late',['cancel','timeout'])
def test_late_packet_cannot_dispatch_or_trigger_another_request(tmp_path,monkeypatch,late):
    agent,ports,gateway,scope=setup_turn(tmp_path,lambda i:commands(i)[1:])
    cancelled=[False];now=[100.0]
    monkeypatch.setattr('python.substrate.editor.modeling_ai.monotonic',lambda:now[0])
    gateway.after_send=lambda:cancelled.__setitem__(0,True) if late=='cancel' else now.__setitem__(0,221)
    with ports['modeling_ai_authority'].approve(scope,cancelled=lambda:cancelled[0]):
        out=agent.call('assistant_turn',dict(text='Сундук',modeling=dict(ticket_id=scope['ticket_id'])))
    assert out['kind']=='conflict' and len(gateway.sent)==1
    assert ports['modeling_drafts'].ids()==[]


def test_iteration_exhaustion_keeps_unfinished_draft_unapplied(tmp_path):
    agent,ports,gateway,scope=setup_turn(tmp_path,lambda i:commands(i)[1:2])
    with ports['modeling_ai_authority'].approve(scope):
        out=agent.call('assistant_turn',dict(text='Сундук',max_turns=1,modeling=dict(ticket_id=scope['ticket_id'])))
    assert out['ok'],out
    assert out['result']['proposal']['exhausted'] is True and len(gateway.sent)==1
    assert out['result']['state']=='modeling_draft'
    assert ports['modeling_store'].load(scope['context']['identity']['model_id'])['session']['undo']==[]
    assert ports['modeling_drafts'].load('proposal')['status']=='open'
