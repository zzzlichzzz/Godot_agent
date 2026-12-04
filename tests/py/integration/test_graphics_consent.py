"""Separate pixel consent via actual HTTP routes; synthetic provider packets only."""
from flask import Flask, jsonify
import pytest
from python.channels.http.routes_chat import register_chat_routes
from python.channels.http.session import HttpSession
from python.channels.http.http_contract import status
from python.kernel.errors import AppError
from tests.py.integration.test_graphics_turn import setup


def http_setup(tmp_path):
    agent, ports, gateway, scope = setup(tmp_path)
    session = HttpSession(); session.gateway = gateway
    session.graphics_manual = ports['graphics_manual']; session.graphics_ai_authority = ports['graphics_ai_authority']
    app = Flask(__name__)
    @app.errorhandler(AppError)
    def typed(error):
        body = dict(ok=False, kind=error.kind, message=error.message)
        return jsonify(body), status(body)
    register_chat_routes(app, agent, session, lambda result: [])
    return app.test_client(), session, gateway, ports, {'X-Graphics-Project':ports['graphics_manual'].project_header}, dict(identity=scope['context']['identity'], expected_revision=0)


def prepare(http, headers, body):
    answer = http.post('/graphics/context/prepare', headers=headers, json=body)
    assert answer.status_code == 200, answer.get_json()
    return answer.get_json()['ticket']


def test_pixel_permission_required_despite_allow_read_and_file_permission(tmp_path):
    http, session, gateway, ports, headers, body = http_setup(tmp_path)
    ticket = prepare(http, headers, body)
    message = dict(text='Synthetic figure', chat_id='manual', allow_read=True, graphics=dict(ticket_id=ticket['ticket_id']))
    assert http.post('/chat', headers=headers, json=message).status_code == 403 and not gateway.sent
    assert http.post('/graphics/context/decision', headers=headers, json=dict(ticket_id=ticket['ticket_id'], approved=False)).status_code == 200
    assert http.post('/chat', headers=headers, json=message).status_code == 403 and not ports['graphics_drafts'].ids()


def test_one_shot_pixel_consent_shared_provider_loop_and_no_second_apply_prompt(tmp_path):
    http, session, gateway, ports, headers, body = http_setup(tmp_path)
    ticket = prepare(http, headers, body)
    for action in gateway.actions:
        if action['action'] == 'graphics_ai': action['draft_id'] = ticket['draft_id']
    assert http.post('/graphics/context/decision', headers=headers, json=dict(ticket_id=ticket['ticket_id'], approved=True)).status_code == 200
    message = dict(text='Synthetic figure', chat_id='manual', max_turns=32, graphics=dict(ticket_id=ticket['ticket_id']))
    answer = http.post('/chat', headers=headers, json=message)
    assert answer.status_code == 200, answer.get_json()
    assert answer.get_json()['state'] == 'graphics_applied' and len(gateway.sent) == 16
    assert http.post('/chat', headers=headers, json=message).status_code == 403 and len(gateway.sent) == 16
    assert len(ports['graphics_store'].load(body['identity']['document_id'])['session']['undo']) == 1


@pytest.mark.parametrize('changed', ['chat', 'recipient', 'expired', 'foreign_project', 'revision'])
def test_stale_or_foreign_pixel_consent_never_sends(tmp_path, changed):
    http, session, gateway, ports, headers, body = http_setup(tmp_path)
    ticket = prepare(http, headers, body)
    if changed == 'chat': gateway.identity = dict(gateway.identity, chat_id='other')
    elif changed == 'recipient': gateway.recipient = dict(kind='browser', name='other')
    elif changed == 'expired': session.graphics_context_ticket['expires'] = 0
    elif changed == 'foreign_project': headers = {'X-Graphics-Project':'0'*64}
    else:
        from tests.py.integration.test_graphics_publication import invoke
        invoke(session_agent(ports, tmp_path), ports, action='batch', identity=body['identity'], expected_revision=0,
               request_id='changed', operations=[dict(op='document_set', name='Changed')])
    answer = http.post('/graphics/context/decision', headers=headers, json=dict(ticket_id=ticket['ticket_id'], approved=True))
    assert answer.status_code in (403, 409), answer.get_json()
    assert not gateway.sent and not ports['graphics_drafts'].ids()


def session_agent(ports, tmp_path):
    from python.runtime.bootstrap import build_agent
    return build_agent(str(tmp_path/'project'), 'test', ports=ports)
