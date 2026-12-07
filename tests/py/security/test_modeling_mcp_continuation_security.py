"""Native continuation retains source pins, WAL recovery and old-ticket denial."""
from copy import deepcopy
import pytest
from python.kernel.errors import AppError
from tests.py.integration.test_modeling_mcp import ai, connected, connection, manual, rpc
from tests.py.integration.test_modeling_mcp_continuation import decide, expire, prepare, seeded


def decision_result(agent,ports,identity,scope,approved=True):
    with ports['modeling_manual'].grant():
        return agent.call('modeling_workspace',dict(action='mcp_decision',identity=identity,
            connection_id=scope['connection_id'],ticket_id=scope['ticket_id'],approved=approved))


def test_continuation_is_not_mcp_manual_authority_or_an_old_ticket(tmp_path):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    other=None
    try:
        before=deepcopy(ports['modeling_drafts'].load(old['draft_id']))
        reply=rpc(server,'tools/call',dict(name='modeling_workspace',arguments=dict(
            action='mcp_prepare',identity=identity,expected_revision=0,connection_id=bridge.connection_id,
            ids=[],fields=['id','type'],request_id='mint',continue_previous=True)))
        assert reply['isError']
        assert ports['modeling_drafts'].load(old['draft_id'])==before
        scope=prepare(agent,ports,server,identity)['scope']
        assert 'scope' not in connection(server)
        assert not ai(server,old,'draft_diagnostics','prepared')['ok']
        decide(agent,ports,identity,scope)
        authority=ports['modeling_ai_authority']
        with authority.approve(old),authority.grant(identity['chat_id']):
            denied=agent.call('modeling_ai',dict(command='draft_diagnostics',identity=identity,
                draft_id=old['draft_id'],request_id='old-process-ticket'))
        assert denied['kind']=='conflict'
        foreign,other=connected(agent,ports)
        assert not ai(foreign,scope,'draft_diagnostics','foreign')['ok']
        assert ai(server,scope,'draft_diagnostics','current')['ok']
    finally:
        if other:other.close()
        bridge.close()


@pytest.mark.parametrize('change',['checkpoint','scope','completion'])
def test_changed_private_draft_after_preview_is_not_rebound(tmp_path,change):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    try:
        scope=prepare(agent,ports,server,identity)['scope']
        drafts,store=ports['modeling_drafts'],ports['modeling_store']
        with store.locked():
            payload=drafts.load(old['draft_id'])
            before=store.digest(payload)
            if change=='checkpoint':payload['checkpoint']['document']['name']='later edit'
            elif change=='scope':payload['scope']['ticket_id']='later-ticket'
            else:payload['completion_request']={'pending':True}
            drafts.save(old['draft_id'],before,payload)
        later=deepcopy(payload)
        denied=decision_result(agent,ports,identity,scope)
        assert denied['kind']=='stale_plan',denied
        assert drafts.load(old['draft_id'])==later
        assert 'scope' not in connection(server)
    finally:
        bridge.close()


@pytest.mark.parametrize('change',['working','fields'])
def test_continuation_never_adopts_a_changed_working_context(tmp_path,change):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    try:
        before=deepcopy(ports['modeling_drafts'].load(old['draft_id']))
        args=dict(action='mcp_prepare',identity=identity,expected_revision=0,
            connection_id=bridge.connection_id,ids=[],fields=old['context']['fields'],
            request_id='changed-context',continue_previous=True)
        if change=='working':
            manual(agent,ports,action='batch',identity=identity,expected_revision=0,request_id='human',
                   operations=[dict(op='add',type='box',id='human')])
            args['expected_revision']=1
        else:args['fields']=['id','type']
        with ports['modeling_manual'].grant():
            denied=agent.call('modeling_workspace',args)
        assert denied['kind']=='stale_plan',denied
        assert ports['modeling_drafts'].load(old['draft_id'])==before
    finally:
        bridge.close()


@pytest.mark.parametrize('stage',['before_draft','after_draft','activate_grant'])
def test_private_rebind_fault_recovers_with_the_same_deadline(tmp_path,monkeypatch,stage):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    try:
        scope=prepare(agent,ports,server,identity)['scope']
        drafts,links=ports['modeling_drafts'],ports['modeling_links']
        original=deepcopy(drafts.load(old['draft_id']))
        save,link_save=drafts.save,links.save
        def broken(id,before,value):
            assert links.load(bridge.connection_id)['grant']['approved_at']>0
            if stage=='before_draft':raise AppError('unavailable','injected before draft CAS')
            save(id,before,value)
            if stage=='after_draft':raise AppError('unavailable','injected after draft CAS')
        def broken_activation(id,before,value):
            if value['grant']['status']=='approved':
                raise AppError('unavailable','injected before activation')
            link_save(id,before,value)
        with monkeypatch.context() as fault:
            fault.setattr(drafts,'save',broken)
            fault.setattr(links,'save',broken_activation)
            denied=decision_result(agent,ports,identity,scope)
        assert denied['kind']=='unavailable',denied
        pending=links.load(bridge.connection_id)['grant']
        assert pending['status']=='prepared' and pending['approved_at']>0
        assert pending['expires_at']-pending['approved_at']==120
        assert 'scope' not in connection(server)
        recovered=decide(agent,ports,identity,scope)
        assert recovered['expires_at']==pending['expires_at']
        assert drafts.load(old['draft_id'])['checkpoint']==original['checkpoint']
        assert connection(server)['scope']==scope
        assert len(drafts.ids())==1
    finally:
        bridge.close()


@pytest.mark.parametrize('stop',['expire','revoke','close','private_edit'])
def test_partial_native_decision_never_recovers_over_a_later_stop(tmp_path,monkeypatch,stop):
    agent,ports,identity,server,bridge,old=seeded(tmp_path)
    try:
        scope=prepare(agent,ports,server,identity)['scope']
        drafts,store=ports['modeling_drafts'],ports['modeling_store']
        original=deepcopy(drafts.load(old['draft_id']))
        def fail_private(*args):raise AppError('unavailable','injected pending activation')
        with monkeypatch.context() as fault:
            fault.setattr(drafts,'save',fail_private)
            assert decision_result(agent,ports,identity,scope)['kind']=='unavailable'
        if stop=='expire':expire(ports,bridge.connection_id)
        elif stop=='revoke':decide(agent,ports,identity,scope,approved=False)
        elif stop=='close':bridge.close()
        else:
            later=dict(original,updated_at=123)
            with store.locked():drafts.save(old['draft_id'],store.digest(original),later)
            original=later
        refused=decision_result(agent,ports,identity,scope)
        assert not refused['ok'] and refused['kind'] in ('conflict','stale_plan','unavailable'),refused
        assert drafts.load(old['draft_id'])==original
        assert 'scope' not in connection(server)
    finally:
        bridge.close()
