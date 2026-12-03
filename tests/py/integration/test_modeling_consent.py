"""Separate context consent, then common automatic working-model completion."""
from flask import Flask,jsonify
import pytest
from python.channels.http.routes_chat import register_chat_routes
from python.channels.http.session import HttpSession
from python.channels.http.http_contract import status
from python.kernel.errors import AppError
from .test_modeling_turn import setup_turn,commands


def http_setup(tmp_path):
    agent,ports,gateway,scope=setup_turn(tmp_path,commands)
    session=HttpSession();session.gateway=gateway
    session.modeling_manual=ports['modeling_manual']
    session.modeling_ai_authority=ports['modeling_ai_authority']
    app=Flask(__name__)
    @app.errorhandler(AppError)
    def typed(error):
        body=dict(ok=False,kind=error.kind,message=error.message)
        return jsonify(body),status(body)
    register_chat_routes(app,agent,session,lambda result:[])
    headers={'X-Modeling-Project':ports['modeling_manual'].project_header}
    body=dict(identity=scope['context']['identity'],expected_revision=0,ids=[],fields=['id','name','geometry'])
    return app.test_client(),session,gateway,ports,headers,body


def prepare(http,headers,body):
    result=http.post('/modeling/context/prepare',headers=headers,json=body).get_json()
    assert result['ok'],result
    return result['ticket']


def test_refusal_and_raw_allow_read_cannot_send_modeling_context(tmp_path):
    http,session,gateway,ports,headers,body=http_setup(tmp_path)
    ticket=prepare(http,headers,body)
    message=dict(text='Создай сундук',chat_id='chat',modeling=dict(ticket_id=ticket['ticket_id']))
    result=http.post('/chat',headers=headers,json=message)
    assert result.status_code==403 and not gateway.sent
    result=http.post('/modeling/context/decision',headers=headers,json=dict(ticket_id=ticket['ticket_id'],approved=False))
    assert result.get_json()['state']=='REJECTED' and not gateway.sent
    assert http.post('/chat',headers=headers,json=message).status_code==403
    assert ports['modeling_drafts'].ids()==[]


def test_one_shot_context_consent_and_no_second_apply_approval(tmp_path):
    http,session,gateway,ports,headers,body=http_setup(tmp_path)
    ticket=prepare(http,headers,body);identity=body['identity']
    for action in gateway.actions:
        if action['action']=='modeling_ai':action['draft_id']=ticket['draft_id']
    approved=http.post('/modeling/context/decision',headers=headers,json=dict(ticket_id=ticket['ticket_id'],approved=True))
    assert approved.status_code==200
    message=dict(text='Создай сундук',chat_id='chat',modeling=dict(ticket_id=ticket['ticket_id']))
    result=http.post('/chat',headers=headers,json=message)
    assert result.status_code==200,result.get_json()
    assert result.get_json()['state']=='modeling_applied' and len(gateway.sent)==5
    checkpoint=ports['modeling_store'].load(identity['model_id'])['session']
    assert len(checkpoint['document']['elements'])==1 and len(checkpoint['undo'])==1
    assert http.post('/chat/modeling/decision',headers=headers,json={}).status_code==404
    assert http.post('/chat',headers=headers,json=message).status_code==403
    assert len(gateway.sent)==5


@pytest.mark.parametrize('change',['chat','recipient','expired','foreign_project'])
def test_changed_destination_or_expired_consent_is_rejected_without_io(tmp_path,change):
    http,session,gateway,ports,headers,body=http_setup(tmp_path)
    ticket=prepare(http,headers,body)
    if change=='chat':gateway.identity=dict(gateway.identity,chat_id='another')
    elif change=='recipient':gateway.recipient=dict(kind='test',provider='different')
    elif change=='expired':session.modeling_context_ticket['expires']=0
    else:headers={'X-Modeling-Project':'0'*64}
    result=http.post('/modeling/context/decision',headers=headers,json=dict(ticket_id=ticket['ticket_id'],approved=True))
    assert result.status_code in (403,409),result.get_json()
    assert not gateway.sent and ports['modeling_drafts'].ids()==[]
