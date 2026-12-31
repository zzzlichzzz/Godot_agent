"""Native button payload is not the digest-bearing public tool contract."""
import pytest
from tests.py.transfer_t1.test_write import physical

def turn(http_client):
    client,_,project,_,headers=http_client
    before=physical(project)
    answer=client.post('/chat',json={'text':'Создай.'},headers=headers)
    assert answer.status_code==200,answer.get_json()
    return answer.get_json(),before

def test_native_chat_exposes_pending_card_without_an_editor_writer(http_client):
    body,before=turn(http_client)
    assert body['answer']==body['text']
    assert body['pending_action']['action']=='transaction'
    assert body['pending_action']['paths']==['res://new.gd']
    assert body['pending_action_description'] and body['preview']['digest']
    assert 'editor_action' not in body and physical(http_client[2])==before

@pytest.mark.parametrize('approved',[True,False],ids=['approve','reject'])
def test_native_approved_only_button_uses_bound_preview_wal(http_client,approved):
    _,before=turn(http_client)
    client,_,project,_,headers=http_client
    response=client.post('/chat/confirm_action',json={'approved':approved},headers=headers)
    assert response.status_code==200,response.get_json()
    body=response.get_json();assert body['state']==('COMMITTED' if approved else 'REJECTED')
    assert body['pending_action'] is None and body['answer'] and not body['plan_started']
    if approved:
        assert body['history_entry_id']==body['entry_id'] and (project/'new.gd').exists()
        assert client.post('/chat/rollback',json={},headers=headers).status_code==200
    assert physical(project)==before
    assert client.post('/chat/confirm_action',json={'approved':True},headers=headers).status_code==400

@pytest.mark.parametrize('path',['/chat/confirm','/chat/confirm_action'],ids=['chat-route','panel-route'])
@pytest.mark.parametrize('approved',[True,False],ids=['commit','reject'])
def test_confirmation_persists_receipt_pointer_only_for_committed_note(http_client,path,approved):
    _,before=turn(http_client)
    client,_,project,_,headers=http_client
    session=client.application.extensions['godot_session']
    session.pending_chat='owner-chat'
    saved=[]
    session.transcript_writer=lambda chat_id,entries,token,receipt_entry_id='': saved.append(
        (chat_id,entries,token,receipt_entry_id))
    response=client.post(path,json={'approved':approved},headers=headers)
    assert response.status_code==200,response.get_json()
    body=response.get_json()
    assert len(saved)==1
    chat_id,entries,token,receipt_entry_id=saved[0]
    assert chat_id=='owner-chat' and entries==[('system',body.get('answer',body.get('message')))]
    assert token==headers['X-Agent-Token']
    assert receipt_entry_id==(body['entry_id'] if approved else '')
    assert (project/'new.gd').exists() is approved
    if approved:
        assert physical(project)!=before
        assert client.post('/chat/rollback',json={'entry_id':receipt_entry_id},headers=headers).status_code==200
    assert physical(project)==before

def test_chat_store_accepts_receipt_only_on_single_system_note(tmp_path):
    from python.substrate.llm.api import chat_store

    chat=chat_store.create_chat(tmp_path)
    entry_id='plan_receipt#1'
    chat_store.append_transcript_entries(tmp_path,chat['id'],[('system','Applied.')],entry_id)
    stored=chat_store.find_chat(tmp_path,chat['id'])['transcript'][-1]
    assert stored=={'role':'system','text':'Applied.','ts':stored['ts'],'receipt_entry_id':entry_id}
    for bad_id,entries in (
        ('../foreign#1',[('system','Applied.')]),
        ('plan_receipt#0',[('system','Applied.')]),
        ('plan_receipt#1',[('agent','Applied.')]),
        ('plan_receipt#1',[('system','Applied.'),('agent','Other.')]),
    ):
        with pytest.raises(ValueError):
            chat_store.append_transcript_entries(tmp_path,chat['id'],entries,bad_id)

@pytest.mark.parametrize('role,info,exposed',[
    ('system',{'id':'plan_receipt#1','blocked':False},True),
    ('system',{'id':'plan_receipt#1','blocked':True},False),
    ('system',None,False),
    ('system',{'id':'plan_other#1','blocked':False},False),
    ('agent',{'id':'plan_receipt#1','blocked':False},False),
],ids=['current-commit','changed-project','missing-wal-entry','foreign-entry-id','non-system-row'])
def test_history_exposes_only_current_validated_system_receipt(role,info,exposed):
    from flask import Flask, jsonify
    from python.channels.http.routes_panel import present_history

    app=Flask(__name__)
    entry_id='plan_receipt#1'
    with app.test_request_context('/chats/open'):
        response=jsonify({'transcript':[{'role':role,'text':'receipt','receipt_entry_id':entry_id}]})
        response=present_history(response,lambda candidate: info if candidate==entry_id else None)
        row=response.get_json()['transcript'][0]
    assert ('receipt_entry_id' in row) is exposed

@pytest.mark.parametrize('extra',[{'digest':'0'*64},{'digest':None},{'plan_id':'foreign'},
    {'exclude':['res://new.gd:1']},{'editor_semantic_hash':'forged'}],ids=['wrong-digest','null-digest','foreign-id','exclude-repreview','no-editor-proof'])
def test_changed_native_confirmation_cannot_apply(http_client,extra):
    _,before=turn(http_client)
    client,_,project,_,headers=http_client
    response=client.post('/chat/confirm_action',json=dict(approved=True,**extra),headers=headers)
    assert response.status_code in (400,409),response.get_json()
    assert physical(project)==before

def test_missing_server_digest_is_not_approval(http_client):
    turn(http_client)
    client,_,project,_,headers=http_client;before=physical(project)
    client.application.extensions['godot_session'].pending.pop('digest')
    response=client.post('/chat/confirm_action',json={'approved':True},headers=headers)
    assert response.status_code==409 and physical(project)==before
