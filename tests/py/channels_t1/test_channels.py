"""In-process HTTP/MCP with synthetic auth and denied real sockets."""
import io
import json
import socket
import sys
import pytest
from python.runtime.bootstrap import build_agent,default_ports
from tests.py.transfer_t1.test_write import client,physical
from tests.py.transfer_t1.test_turn import OfflineGateway,packet
from python.channels.http.app import create_app
from python.channels.mcp.stdio import serve_stdio

@pytest.fixture
def http_client(client,tmp_path):
    _,project,state=client
    state.mkdir(exist_ok=True);(state/'godot_agent_token.txt').write_text('SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET',encoding='utf-8')
    ports=default_ports(project,'cli',state_dir=state)
    ports['chat_gateway']=OfflineGateway([packet(dict(action='create_file',path='res://new.gd',content='extends Node\n'),text='Создам файл.'), packet(dict(action='create_file',path='res://second.gd',content='extends Node2D\n'),text='Создам второй файл.'), packet(dict(action='patch_file',path='res://new.gd',search='extends Node',replace='extends CharacterBody2D'),text='Изменю первый файл.')])
    agent=build_agent(project,profile='cli',state_dir=state,ports=ports)
    app=create_app(project,state,agent=agent,native_routes=False,project_writer=ports['writer'])
    return app.test_client(),agent,project,state,{'X-Agent-Token':'SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET'}

def test_http_chat_confirm_rollback_same_agent_no_implicit_write(http_client):
    client,_,project,_,headers=http_client;before=physical(project)
    response=client.post('/chat',json={'text':'Создай.'},headers=headers)
    assert response.status_code==200,response.get_json()
    body=response.get_json();assert body['pending_confirmation'] and physical(project)==before
    assert client.post('/chat/confirm',json={},headers=headers).status_code==400
    assert physical(project)==before
    applied=client.post('/chat/confirm',json={'approved':True},headers=headers)
    assert applied.status_code==200 and applied.get_json()['state']=='COMMITTED'
    assert (project/'new.gd').exists()
    assert client.post('/chat/rollback',json={},headers=headers).status_code==200
    assert physical(project)==before

def test_rollback_preview_addresses_each_committed_entry(http_client):
    client,_,project,state,headers=http_client
    before=physical(project)
    entry_ids=[]
    for prompt in ('Создай первый файл.', 'Создай второй файл.'):
        pending=client.post('/chat',json={'text':prompt},headers=headers)
        assert pending.status_code==200,pending.get_json()
        assert pending.get_json()['pending_confirmation']
        applied=client.post('/chat/confirm',json={'approved':True},headers=headers)
        assert applied.status_code==200,applied.get_json()
        assert applied.get_json()['state']=='COMMITTED'
        entry_ids.append(applied.get_json()['entry_id'])
    assert entry_ids[0]!=entry_ids[1]
    assert (project/'new.gd').is_file() and (project/'second.gd').is_file()

    malformed_preview=client.post('/chat/rollback/preview',data=b'{"entry_id":',content_type='application/json',headers=headers)
    malformed_apply=client.post('/chat/rollback',data=b'{"entry_id":',content_type='application/json',headers=headers)
    assert malformed_preview.status_code==400 and malformed_apply.status_code==400
    assert (project/'new.gd').is_file() and (project/'second.gd').is_file()

    first=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[0]},headers=headers)
    second=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[1]},headers=headers)
    missing=client.post('/chat/rollback/preview',json={'entry_id':'missing-plan#1'},headers=headers)
    journal_before={path.name:path.read_bytes() for path in state.glob('*.jsonl')}
    project_before_chain=physical(project)
    chain=client.post('/chat/plan/rollback_chain',json={'chain_id':entry_ids[1].split('#',1)[0],'force':False},headers=headers)
    assert chain.status_code==409 and chain.get_json()['kind']=='conflict'
    assert 'стадий пакета' in chain.get_json()['error']
    assert physical(project)==project_before_chain
    assert {path.name:path.read_bytes() for path in state.glob('*.jsonl')}==journal_before
    (state/'outside.jsonl').write_text('{"state":"PREPARED","plan":{"steps":[],"expected":{}},"detail":{"action":{}}}' + '\n' + '{"state":"COMMITTED","result":{"entry_id":"../outside#1","receipts":[]}}' + '\n',encoding='utf-8')
    traversal=client.post('/chat/rollback/preview',json={'entry_id':'../outside#1'},headers=headers)
    unicode_ordinal=client.post('/chat/rollback/preview',json={'entry_id':'missing-plan#²'},headers=headers)
    journal_path=state/'outside.jsonl'
    outside_before=journal_path.read_bytes()
    traversal_apply=client.post('/chat/rollback',json={'entry_id':'../outside#1'},headers=headers)
    unicode_apply=client.post('/chat/rollback',json={'entry_id':'missing-plan#²'},headers=headers)

    assert first.status_code==second.status_code==missing.status_code==traversal.status_code==unicode_ordinal.status_code==200
    assert traversal_apply.status_code==unicode_apply.status_code==400
    assert journal_path.read_bytes()==outside_before
    first_body,second_body,missing_body,traversal_body=first.get_json(),second.get_json(),missing.get_json(),traversal.get_json()
    assert first_body['found'] is True and first_body['blocked'] is False and first_body['entry_id']==entry_ids[0]
    assert second_body['found'] is True and second_body['blocked'] is False and second_body['entry_id']==entry_ids[1]
    assert first_body['description'] and second_body['description']
    assert missing_body['found'] is False and missing_body['gone'] is True
    assert traversal_body['found'] is False and traversal_body['gone'] is True
    assert unicode_ordinal.get_json()['found'] is False and unicode_ordinal.get_json()['gone'] is True

    rolled_first=client.post('/chat/rollback',json={'entry_id':entry_ids[0]},headers=headers)
    assert rolled_first.status_code==200,rolled_first.get_json()
    assert 'res://new.gd' in rolled_first.get_json()['paths']
    assert not (project/'new.gd').exists() and (project/'second.gd').is_file()
    rolled_second=client.post('/chat/rollback',json={'entry_id':entry_ids[1]},headers=headers)
    assert rolled_second.status_code==200,rolled_second.get_json()
    assert 'res://second.gd' in rolled_second.get_json()['paths']
    assert physical(project)==before

def test_rollback_preview_blocks_changed_bytes_and_server_rechecks(http_client):
    client,_,project,_,headers=http_client
    before=physical(project)
    entry_ids=[]
    for prompt in ('Создай первый файл.', 'Создай второй файл.', 'Измени первый файл.'):
        pending=client.post('/chat',json={'text':prompt},headers=headers)
        assert pending.status_code==200,pending.get_json()
        assert pending.get_json()['pending_confirmation']
        applied=client.post('/chat/confirm',json={'approved':True},headers=headers)
        assert applied.status_code==200,applied.get_json()
        assert applied.get_json()['state']=='COMMITTED'
        entry_ids.append(applied.get_json()['entry_id'])

    first=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[0]},headers=headers).get_json()
    second=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[1]},headers=headers).get_json()
    third=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[2]},headers=headers).get_json()
    assert first['found'] and first['blocked'] is True
    assert second['found'] and second['blocked'] is False
    assert third['found'] and third['blocked'] is False

    (project/'second.gd').write_bytes(b'foreign edit\n')
    changed_preview=client.post('/chat/rollback/preview',json={'entry_id':entry_ids[1]},headers=headers).get_json()
    assert changed_preview['found'] and changed_preview['blocked']
    assert 'не удалось проверить' in changed_preview['description'].lower()
    changed=physical(project)
    refused=client.post('/chat/rollback',json={'entry_id':entry_ids[1]},headers=headers)
    assert refused.status_code==409 and physical(project)==changed
    (project/'second.gd').write_bytes(b'extends Node2D\n')

    earlier=client.post('/chat/rollback',json={'entry_id':entry_ids[0]},headers=headers)
    assert earlier.status_code==409
    assert (project/'new.gd').read_bytes()==b'extends CharacterBody2D\n'
    assert client.post('/chat/rollback',json={'entry_id':entry_ids[1]},headers=headers).status_code==200
    assert client.post('/chat/rollback',json={'entry_id':entry_ids[2]},headers=headers).status_code==200
    assert client.post('/chat/rollback',json={'entry_id':entry_ids[0]},headers=headers).status_code==200
    assert physical(project)==before

def test_rollback_preview_checks_case_only_directory_post_state(tmp_path):
    import os
    from python.runtime.panel_services import PanelServices

    source=tmp_path/'Scripts'
    destination=tmp_path/'scripts'
    source.mkdir()
    (source/'hero.gd').write_bytes(b'extends Node\n')
    os.rename(source,destination)

    service=PanelServices.__new__(PanelServices)
    service.project=str(tmp_path)
    from python.substrate.fs.atomic_write import AtomicFileWriter
    service.writer=AtomicFileWriter(tmp_path)
    plan={
        'steps':[{'target':'res://Scripts','op':'dir_case',
                  'payload':{'dest':'res://scripts'},'expected_hash':''}],
        'expected':{'res://Scripts':'','res://scripts':''},
    }
    receipts=[{'step_id':'res://Scripts','applied_hash':''}]
    case_only_identity=source.exists() and destination.exists() and os.path.samefile(source,destination)
    assert service._rollback_post_state_changed(plan,receipts) is (not case_only_identity)

    if case_only_identity:
        (destination/'user-added.txt').write_bytes(b'keep this file')
        assert service._rollback_post_state_changed(plan,receipts) is False
        wrong_case=tmp_path/'SCRIPTS'
        os.rename(destination,wrong_case)
        assert service._rollback_post_state_changed(plan,receipts) is True

def test_rollback_preview_blocks_foreign_children_of_created_directory(tmp_path):
    import hashlib
    from python.runtime.panel_services import PanelServices
    from python.substrate.fs.atomic_write import AtomicFileWriter

    directory=tmp_path/'generated'
    directory.mkdir()
    file=directory/'hero.gd'
    file.write_bytes(b'extends Node\n')
    directory_proof=AtomicFileWriter(tmp_path).directory_identity('generated')
    plan={
        'steps':[{'target':'res://generated','op':'mkdir','expected_hash':''},
                 {'target':'res://generated/hero.gd','op':'create','expected_hash':''}],
        'expected':{'res://generated':'','res://generated/hero.gd':''},
    }
    receipts=[{'step_id':'res://generated','applied_hash':directory_proof,'undo_token':directory_proof},
              {'step_id':'res://generated/hero.gd',
               'applied_hash':hashlib.sha256(file.read_bytes()).hexdigest()}]
    service=PanelServices.__new__(PanelServices)
    service.project=str(tmp_path)
    service.writer=AtomicFileWriter(tmp_path)

    assert service._rollback_post_state_changed(plan,receipts) is False
    (directory/'user-data.txt').write_bytes(b'preserve this')
    assert service._rollback_post_state_changed(plan,receipts) is True

def test_rollback_preview_fails_closed_without_writer():
    from python.runtime.panel_services import PanelServices

    service=PanelServices.__new__(PanelServices)
    service.writer=None
    plan={'steps':[{'target':'res://generated.gd','op':'create','expected_hash':''}],
          'expected':{'res://generated.gd':''}}
    receipts=[{'step_id':'res://generated.gd','applied_hash':'a'*64}]
    assert service._rollback_post_state_changed(plan,receipts) is True

@pytest.mark.parametrize('path',['/chat','/chat/confirm','/init','/tools/call','/chat/editor/sync'])
def test_missing_or_wrong_auth_is_denied_before_json(http_client,path):
    client,_,project,_,_=http_client;before=physical(project)
    for headers in ({},{'X-Agent-Token':'SYNTHETIC-WRONG'}):
        answer=client.post(path,data=b'not JSON',content_type='application/json',headers=headers)
        assert answer.status_code==403
    assert physical(project)==before

def test_other_project_and_policy_escalation_fail_closed(http_client,tmp_path):
    client,_,project,state,headers=http_client;before=physical(project)
    for body in ({'project_root':str(tmp_path/'foreign')},{'user_data_dir':str(tmp_path/'foreign')},{'allow_self_edit':True}):
        response=client.post('/init',json=body,headers=headers);assert response.status_code in (403,409)
    assert physical(project)==before

def test_body_bounds_and_nonobject(http_client):
    client,_,_,_,headers=http_client
    assert client.post('/init',json=[],headers=headers).status_code==400
    assert client.post('/init',data=b' '*1_000_001,content_type='application/json',headers=headers).status_code==413
    assert client.get('/health').get_json()['provider_live_verified'] is False

def test_missing_token_cannot_start_server(client):
    agent,project,state=client
    from python.kernel.errors import AppError
    with pytest.raises(AppError,match='token'):create_app(project,state,agent=agent,native_routes=False)

def test_mcp_stdio_list_call_notifications_errors_without_network(client):
    agent,project,_=client;before=physical(project)
    messages=[dict(jsonrpc='2.0',id=1,method='initialize',params={}),dict(jsonrpc='2.0',method='notifications/initialized'),
              dict(jsonrpc='2.0',id=2,method='tools/list'),dict(jsonrpc='2.0',id=3,method='tools/call',params={'name':'assistant_confirm','arguments':{'plan_id':'missing','digest':'a'*64,'approved':True}})]
    source=io.BytesIO(('\n'.join(json.dumps(m) for m in messages)+'\nnot-json\n').encode());target=io.StringIO()
    serve_stdio(agent,source,target);replies=[json.loads(s) for s in target.getvalue().splitlines()]
    assert [r['id'] for r in replies]==[1,2,3,None]
    guide=replies[0]['result']['instructions'];assert 'tree' in guide and 'explicit approval' in guide
    names={t['name'] for t in replies[1]['result']['tools']};assert {'assistant_plan','assistant_confirm','assistant_rollback'}<=names
    assert 'tree' in names
    assert replies[2]['result']['isError'] and replies[3]['error']['code']==-32700 and physical(project)==before

def test_native_route_binding_restores_base_owner(client):
    agent,project,state=client;state.mkdir(exist_ok=True)
    (state/'godot_agent_token.txt').write_text('SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET',encoding='utf-8')
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register();owner=sys.modules['server_state'];before=physical(project)
    app=create_app(project,state,agent=agent,native_routes=True)
    assert sys.modules['server_state'] is owner
    assert app.extensions['native_references'].routes.S is app.extensions['native_references'].state
    client=app.test_client();headers={'X-Agent-Token':'SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET'}
    answer=client.post('/api/providers',json={},headers=headers)
    assert answer.status_code==200,answer.get_json()
    assert 'providers' in answer.get_json() and physical(project)==before

def test_default_http_composition_uses_native_api_offline_and_external_profile(client,monkeypatch):
    _,project,state=client;state.mkdir(exist_ok=True);before=physical(project)
    token='SYNTHETIC-HTTP-T1-NOT-A-REAL-SECRET'
    (state/'godot_agent_token.txt').write_text(token,encoding='utf-8')
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    import api_backend
    calls=[]
    def offline(self,prompt,**kwargs):
        calls.append((prompt,kwargs))
        return packet(dict(action='create_file',path='res://composed.gd',content='extends Node\n'),text='Подготовлю файл.')
    monkeypatch.setattr(api_backend.ApiBackend,'send',offline)
    app=create_app(project,state,native_routes=True)
    gateway=app.extensions['godot_session'].gateway
    assert gateway.state_dir==state and gateway.config_dir==state/'api_config'
    response=app.test_client().post('/chat',json={'text':'Подготовь.'},headers={'X-Agent-Token':token})
    assert response.status_code==200,response.get_json()
    assert response.get_json()['pending_confirmation'] and calls and physical(project)==before

def test_stop_on_injected_agent_has_no_private_context_dependency(http_client):
    client,_,project,_,headers=http_client;before=physical(project)
    response=client.post('/chat/stop',json={},headers=headers)
    assert response.status_code==200 and response.get_json()['ok'] is False
    assert physical(project)==before
