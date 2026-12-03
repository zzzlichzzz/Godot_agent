"""MCP metadata, JSON and another connection never mint manual/draft consent."""
import json
from tests.py.integration.test_modeling_mcp import setup,permit,ai,rpc,manual,connection,URI


def test_mcp_json_and_metadata_cannot_approve_or_accept(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    for args in [dict(action='mcp_decision',identity=identity,connection_id=bridge.connection_id,
                      ticket_id=scope['ticket_id'],approved=True),
                 dict(action='draft_accept',identity=identity,draft_id=scope['draft_id'],
                      expected_revision=0,request_id='invented-confirmation')]:
        request=dict(jsonrpc='2.0',id=9,method='tools/call',params=dict(
            name='modeling_workspace',arguments=args,_meta={'ai.opencode/sessionID':'pretend-native'}))
        payload=server.handle(request)['result']
        assert json.loads(payload['content'][0]['text'])['kind']=='unavailable'
    assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==0
    bridge.close()


def test_mcp_unknown_resource_and_pathlike_connection_are_not_filesystem_access(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    result=server.handle(dict(jsonrpc='2.0',id=2,method='resources/read',
                             params=dict(uri='file:///outside-project')))
    assert result['error']['code']==-32602
    with ports['modeling_manual'].grant():
        result=agent.call('modeling_workspace',dict(action='mcp_prepare',identity=identity,
            expected_revision=0,connection_id='../foreign',ids=[],fields=['id'],request_id='prepare'))
    assert result['kind']=='invalid_input'
    assert 'scope' not in connection(server)
    bridge.close()


def test_approval_retry_does_not_renew_deadline_and_prepare_retry_is_body_bound(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    args=dict(action='mcp_prepare',identity=identity,expected_revision=0,
              connection_id=bridge.connection_id,ids=[],fields=['id'],request_id='same-prepare')
    first=manual(agent,ports,**args)
    assert manual(agent,ports,**args)==first
    with ports['modeling_manual'].grant():
        changed=agent.call('modeling_workspace',dict(args,fields=['name']))
    assert changed['kind']=='conflict'
    decision=dict(action='mcp_decision',identity=identity,connection_id=bridge.connection_id,
                  ticket_id=first['scope']['ticket_id'],approved=True)
    expiry=manual(agent,ports,**decision)['expires_at']
    assert manual(agent,ports,**decision)['expires_at']==expiry
    bridge.close()


def test_mcp_private_receipt_interruption_retries_batch_once(tmp_path,monkeypatch):
    agent,ports,identity,server,bridge=setup(tmp_path)
    scope=permit(agent,ports,server,identity)
    assert ai(server,scope,'draft_create','create',expected_revision=0)['ok']
    links=ports['modeling_links'];save=links.save
    calls=[]
    def interrupt(id,before,value):
        calls.append(True)
        if len(calls)==2:raise OSError('interrupted after private draft effect')
        return save(id,before,value)
    monkeypatch.setattr(links,'save',interrupt)
    body=dict(expected_revision=0,operations=[dict(op='add',type='box',id='single')])
    first=ai(server,scope,'draft_batch','retry',**body)
    assert first['kind']=='internal'
    second=ai(server,scope,'draft_batch','retry',**body)
    assert second['ok'] and second['result']['revision']==1
    assert second['result']['summary']['elements']==1
    assert ai(server,scope,'draft_batch','retry',**body)==second
    bridge.close()
