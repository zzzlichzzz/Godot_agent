"""Real MCP envelopes and dispatcher; trusted decisions are separate native calls."""
import json
import pytest
from uuid import uuid4
from python.channels.mcp.server import McpServer
from python.runtime.mcp_services import modeling_bridge
from tests.py.integration.test_modeling_ai import assembled_ai

URI='godot-agent://modeling/connection'
FIELDS=['id','type','name','position','basis','geometry','parent','pivot','material']


def manual(agent,ports,**args):
    with ports['modeling_manual'].grant():
        answer=agent.call('modeling_workspace',args)
    assert answer['ok'],answer
    return answer['result']


def rpc(server,method,params=None):
    answer=server.handle(dict(jsonrpc='2.0',id=1,method=method,params=params or {}))
    assert 'error' not in answer,answer
    return answer['result']


def connected(agent,ports):
    bridge=modeling_bridge(agent,ports)
    server=McpServer(agent,modeling=bridge)
    rpc(server,'initialize',dict(clientInfo=dict(name='OpenCode test',version='1')))
    assert rpc(server,'resources/list')['resources'][0]['uri']==URI
    return server,bridge


def connection(server):
    return json.loads(rpc(server,'resources/read',dict(uri=URI))['contents'][0]['text'])


def ai(server,scope,command,request_id,**extra):
    args=dict(command=command,identity=scope['context']['identity'],
              draft_id=scope['draft_id'],request_id=request_id,**extra)
    reply=rpc(server,'tools/call',dict(name='modeling_ai',arguments=args))
    return json.loads(reply['content'][0]['text'])


def permit(agent,ports,server,identity,approved=True):
    prepared=manual(agent,ports,action='mcp_prepare',identity=identity,
        expected_revision=0,connection_id=connection(server)['connection_id'],
        ids=[],fields=FIELDS,request_id=uuid4().hex)
    # Exact context is visible to the human before, not to the MCP client.
    assert 'scope' not in connection(server)
    assert prepared['scope']['context']['images'] is False
    manual(agent,ports,action='mcp_decision',identity=identity,
        connection_id=connection(server)['connection_id'],
        ticket_id=prepared['scope']['ticket_id'],approved=approved)
    return prepared['scope']


def setup(tmp_path):
    agent,ports=assembled_ai(tmp_path)
    identity=manual(agent,ports,action='new',request_id='new',chat_id='mcp-chat',name='MCP owned')['identity']
    server,bridge=connected(agent,ports)
    return agent,ports,identity,server,bridge


def test_mcp_context_consent_then_auto_apply_and_one_undo(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    assert connection(server)['scope']==scope
    created=ai(server,scope,'draft_create','create',expected_revision=0)
    assert created['ok']
    changed=ai(server,scope,'draft_batch','box',expected_revision=0,
               operations=[dict(op='add',type='box',id='part')])
    assert changed['ok'] and changed['result']['state']=='DRAFT'
    assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==0
    offered=ai(server,scope,'draft_offer','offer')
    assert offered['ok'] and offered['result']['state']=='APPLIED',offered
    assert ai(server,scope,'draft_offer','offer')==offered
    assert not ai(server,scope,'draft_batch','late',expected_revision=1,
                  operations=[dict(op='delete',ids=['part'])])['ok']
    assert offered['result']['receipt']['accepted_draft']==scope['draft_id']
    assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==1
    assert manual(agent,ports,action='undo',identity=identity,expected_revision=1,
                  request_id='undo')['summary']['elements']==0
    bridge.close()


def test_mcp_no_context_before_consent_refusal_and_foreign_connection(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity,approved=False)
    assert 'scope' not in connection(server)
    assert not ai(server,scope,'draft_create','refused',expected_revision=0)['ok']
    scope=permit(agent,ports,server,identity)
    foreign,other=connected(agent,ports)
    assert connection(foreign)['connection_id']!=connection(server)['connection_id']
    assert not ai(foreign,scope,'draft_create','theft',expected_revision=0)['ok']
    direct=agent.call('modeling_ai',dict(command='draft_create',identity=identity,
        draft_id=scope['draft_id'],request_id='json-is-not-consent',expected_revision=0))
    assert direct['kind']=='unavailable'
    assert ports['modeling_drafts'].ids()==[]
    other.close();bridge.close()


@pytest.mark.parametrize('change',['manual','expire','revoke','close'])
def test_mcp_stale_expired_revoked_or_closed_scope_cannot_mutate(tmp_path,change):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
    if change=='manual':
        manual(agent,ports,action='batch',identity=identity,expected_revision=0,
               request_id='human',operations=[dict(op='add',type='box',id='human')])
    elif change=='expire':
        links=ports['modeling_links']
        with ports['modeling_store'].locked():
            record=links.load(bridge.connection_id)
            before=ports['modeling_store'].digest(record)
            record['grant']['expires_at']=0
            links.save(bridge.connection_id,before,record)
    elif change=='revoke':
        manual(agent,ports,action='mcp_decision',identity=identity,
            connection_id=bridge.connection_id,ticket_id=scope['ticket_id'],approved=False)
    else:bridge.close()
    before=ports['modeling_drafts'].load(scope['draft_id'])
    result=ai(server,scope,'draft_batch','late',expected_revision=0,
              operations=[dict(op='add',type='box',id='forbidden')])
    assert not result['ok']
    assert ports['modeling_drafts'].load(scope['draft_id'])==before
    bridge.close()


def test_mcp_request_budget_idempotency_and_no_manual_scope(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    first=ai(server,scope,'draft_create','create',expected_revision=0)
    assert first['ok'],first
    assert ai(server,scope,'draft_create','create',expected_revision=0)==first
    assert ai(server,scope,'draft_create','create',expected_revision=1)['kind']=='conflict'
    for i in range(6):assert ai(server,scope,'draft_diagnostics','read'+str(i))['ok']
    assert not ai(server,scope,'draft_diagnostics','no-last-slot')['ok']
    assert ai(server,scope,'draft_offer','last-slot')['ok']
    result=rpc(server,'tools/call',dict(name='modeling_workspace',arguments=dict(action='list')))
    assert json.loads(result['content'][0]['text'])['kind']=='unavailable'
    bridge.close()


def test_bounded_surface_report_persists_and_replays_before_and_after_apply(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        scope=permit(agent,ports,server,identity)
        assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
        operations=[dict(op='add',type='box',id='p'+str(i),name='\U0001f600'*256)
                    for i in range(24)]
        batch=ai(server,scope,'draft_batch','overlap-limit',expected_revision=0,operations=operations)
        assert batch['ok'],batch
        assert ai(server,scope,'draft_batch','overlap-limit',expected_revision=0,operations=operations)==batch
        report=batch['result']['diagnostics']
        assert report['valid'] is False
        assert len(report['issues'])==257
        assert report['issues'][-1]['reason']=='issue_limit'
        assert len(json.dumps(batch,ensure_ascii=True).encode('utf-8'))<2*1024*1024
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==0
        offered=ai(server,scope,'draft_offer','offer')
        assert offered['ok'] and offered['result']['state']=='APPLIED',offered
        assert offered['result']['diagnostics']==report
        assert ai(server,scope,'draft_offer','offer')==offered
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==24
        assert manual(agent,ports,action='undo',identity=identity,expected_revision=1,
                      request_id='undo')['summary']['elements']==0
    finally:
        bridge.close()
