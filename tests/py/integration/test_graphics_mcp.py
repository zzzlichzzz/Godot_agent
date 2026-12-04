"""MCP translation and exact native approval over real private WAL/lease adapters."""
import json
from base64 import b64decode
from python.channels.mcp.server import McpServer
from python.runtime.mcp_services import graphics_bridge
from python.formats.png import decode
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_modeling_workspace import assembled
from tests.py.integration.test_graphics_ai import PLAN


def rpc(server, method, **params):
    result=server.handle(dict(jsonrpc='2.0',id=1,method=method,params=params))
    assert 'result' in result,result
    return result['result']


def test_mcp_pixels_are_available_only_to_exact_approved_live_connection(tmp_path):
    agent,ports=assembled(tmp_path); bridge=graphics_bridge(agent,ports); server=McpServer(agent,graphics=bridge)
    rpc(server,'initialize',clientInfo=dict(name='Synthetic drawing MCP'))
    try:
        resource=bridge.resource(); connection=resource['connection_id']
        assert resource['consent']=='not_requested' and 'scope' not in resource
        identity=invoke(agent,ports,action='new',request_id='new',chat_id='manual',name='Synthetic',width=4,height=4)['identity']
        args=dict(command='draft_create',identity=identity,draft_id='fake',request_id='create',plan=PLAN)
        assert rpc(server,'tools/call',name='graphics_ai',arguments=args)['isError']
        grant=invoke(agent,ports,action='mcp_prepare',identity=identity,expected_revision=0,request_id='prepare',connection_id=connection)
        assert bridge.resource()['consent']=='prepared' and 'scope' not in bridge.resource()
        invoke(agent,ports,action='mcp_decision',identity=identity,connection_id=connection,ticket_id=grant['scope']['ticket_id'],approved=True)
        args['draft_id']=bridge.resource()['scope']['draft_id']
        assert not rpc(server,'tools/call',name='graphics_ai',arguments=args)['isError']
        args.update(command='draft_batch',request_id='silhouette',expected_revision=0,operations=[dict(op='rectangle',rect=[1,1,2,2],color=[0,0,0,255],filled=True)])
        args.pop('plan')
        assert not rpc(server,'tools/call',name='graphics_ai',arguments=args)['isError']
        args.update(command='draft_preview',request_id='preview',query=dict(x=0,y=0,width=4,height=4))
        args.pop('operations');args.pop('expected_revision')
        response=rpc(server,'tools/call',name='graphics_ai',arguments=args)
        assert [v['type'] for v in response['content']]==['text','image'] and not response['isError']
        assert json.loads(response['content'][0]['text'])['result']['mask']==['0000','0110','0110','0000']
        width,height,pixels=decode(b64decode(response['content'][1]['data']))
        assert (width,height)==(4,4) and pixels[20:28]==bytes([0,0,0,255])*2
        invoke(agent,ports,action='mcp_decision',identity=identity,connection_id=connection,ticket_id=grant['scope']['ticket_id'],approved=False)
        assert rpc(server,'tools/call',name='graphics_ai',arguments=args)['isError']
        assert not ports['graphics_store'].load(identity['document_id'])['dirty']
    finally:bridge.close()


def test_mcp_scope_does_not_grant_native_or_modeling_authority(tmp_path):
    agent,ports=assembled(tmp_path); bridge=graphics_bridge(agent,ports); bridge.start(dict(name='Test'))
    try:
        identity=invoke(agent,ports,action='new',request_id='new',chat_id='manual',name='Test',width=4,height=4)['identity']
        grant=invoke(agent,ports,action='mcp_prepare',identity=identity,expected_revision=0,request_id='prepare',connection_id=bridge.connection_id)
        invoke(agent,ports,action='mcp_decision',identity=identity,connection_id=bridge.connection_id,ticket_id=grant['scope']['ticket_id'],approved=True)
        with bridge.scope():
            assert not agent.call('graphics_workspace',dict(action='read',identity=identity))['ok']
            assert not agent.call('modeling_ai',dict(command='draft_read',identity=identity,draft_id='x',request_id='x'))['ok']
        bridge.close()
        assert bridge.resource()['consent']=='revoked'
    finally:bridge.close()
