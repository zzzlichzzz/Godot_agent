"""Authenticated HTTP contracts; an invalid request cannot consume state or start work."""
import pytest

from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.panel_tf.test_tf6_models import state_bytes
from tests.py.transfer_t1.test_write import client


def test_routing_and_redacted_diagnostics(cold_tf6, caplog):
    http, headers, _, _, (_, _, app) = cold_tf6
    def broken():
        raise RuntimeError('fixture-private-text')
    app.add_url_rule('/fixture-failure', view_func=broken)
    missing = http.get('/missing-page', headers=headers)
    assert missing.status_code == 404 and missing.json['kind'] == 'not_found'
    assert http.post('/missing-page', headers=headers).status_code == 404
    assert http.get('/missing-page').status_code == 403
    wrong = http.get('/chat/confirm', headers=headers)
    assert wrong.status_code == 405 and 'POST' in wrong.allow
    failure = http.get('/fixture-failure', headers=headers)
    assert failure.status_code == 500 and failure.json['kind'] == 'internal'
    assert 'RuntimeError' in caplog.text and 'fixture-private-text' not in caplog.text + failure.get_data(as_text=True)
    assert http.get('/health').json['ok']


@pytest.mark.parametrize('url,fields', [('/chats/new', {'kind':1}), ('/chats/open', {'id':[]}),
    ('/chats/rename', {'id':'old','title':7}), ('/chats/delete', {'id':False}),
    ('/chats/model', {'model':2}), ('/api/test', {'provider':True}),
    ('/api/models/refresh', {'free_only':'false'}), ('/api/models/scan', {'provider':'openrouter'}),
    ('/api/models/scan', {'force':'false'})])
def test_control_fields_rejected_before_native_handler(cold_tf6, monkeypatch, url, fields):
    http, headers, _, calls, (_, _, app) = cold_tf6
    endpoint = app.url_map.bind('localhost').match(url, method='POST')[0]
    monkeypatch.setitem(app.view_functions, endpoint, lambda: pytest.fail('invalid envelope dispatched'))
    response = http.post(url, json=fields, headers=headers)
    assert (response.status_code, response.json['kind']) == (400, 'invalid_input') and not calls


def test_rejected_settings_preserve_whole_form(cold_tf6):
    http, headers, state, calls, _ = cold_tf6
    def save(**fields):return http.post('/api/settings/set',json=dict(provider='openrouter', **fields),headers=headers)
    assert save(model='original').status_code == 200
    before = state_bytes(state)
    for fields,status in [(dict(key=[],model='changed'),400), (dict(model=False),400),
            (dict(model='changed',base_url='example.invalid'),400),
            (dict(model='changed',proxy={'enabled':True,'host':''}),400),
            (dict(model='changed',proxy={'port':True}),400), (dict(model='changed',delete_key_index=999),400),
            (dict(model='changed',catalog={'enabled':0}),400), (dict(model='changed',dns={'enabled':'no'}),400),
            (dict(model='changed',dns={'enabled':True}),503)]:
        result = save(**fields)
        assert result.status_code == status and result.json['ok'] is False
        assert state_bytes(state) == before
    assert save(model='after').status_code == 200 and before != state_bytes(state) and not calls


def test_tools_and_bad_chat_envelopes(cold_tf6):
    http, headers, _, _, (_, _, app) = cold_tf6
    session = app.extensions['godot_session']; ticket=object();session.ticket=ticket
    for fields in ({}, {'prompt':'  '}, {'message':42}, {'prompt':'ok','max_turns':0}):
        r=http.post('/chat',json=fields,headers=headers)
        assert (r.status_code,r.json['kind'])==(400,'invalid_input') and session.ticket is ticket
    for payload,status,kind in [({},400,'invalid_input'),({'name':'read','args':None},400,'invalid_input'),
            ({'name':'fixture_unknown'},404,'unknown_tool'),({'name':'read','args':{'path':1}},400,'invalid_input')]:
        r=http.post('/tools/call',json=payload,headers=headers)
        assert (r.status_code,r.json['kind'])==(status,kind) and not r.json['ok']
    assert http.get('/tools/list',headers=headers).json['ok']


@pytest.mark.parametrize('raw',[ '{}'.encode('utf-16'), '{}'.encode('utf-8-sig'), b'{"value":0,"value":1}', b'{"value":NaN}' ])
def test_ambiguous_wire_json_is_not_dispatched(cold_tf6,raw):
    http,headers,_,_,_=cold_tf6
    r=http.post('/init',data=raw,content_type='application/json',headers=headers)
    assert r.status_code==400 and r.json['kind']=='invalid_input'
    assert http.post('/init',json={},headers=headers).json['ok']
