"""Real registered dispatcher and the fixed native route, no side executor."""
from flask import Flask
from python.channels.http.routes_modeling import register_modeling_routes as register
from tests.py.integration.test_modeling_workspace import assembled


def test_route_uses_fixed_tool_and_scope_does_not_escape(tmp_path):
    agent,ports=assembled(tmp_path)
    class Session:
        modeling_manual=ports['modeling_manual']
    app=Flask(__name__)
    register(app,agent,Session())
    with app.test_client() as http:
        headers={'X-Modeling-Project':ports['modeling_manual'].project_header}
        result=http.post('/modeling/manual',headers=headers,json=dict(action='new',request_id='new',name='Box',chat_id='chat')).get_json()
        assert result['ok'],result
        assert result['result']['summary']['revision']==0
        denied=agent.call('modeling_workspace',dict(action='list'))
        assert denied['kind']=='unavailable'
        invalid=http.post('/modeling/manual',headers=headers,json=dict(action='new',chat_id='chat',tool='assistant_confirm')).get_json()
        assert invalid['kind']=='invalid_input'


def test_missing_or_foreign_project_binding_cannot_list_or_create(tmp_path):
    agent,ports=assembled(tmp_path)
    class Session:
        modeling_manual=ports['modeling_manual']
    app=Flask(__name__)
    register(app,agent,Session())
    with app.test_client() as http:
        for headers in ({},{'X-Modeling-Project':'0'*64},{'X-Modeling-Project':'x'*64},{'X-Modeling-Project':'я'*64}):
            for action in ('list','new'):
                result=http.post('/modeling/manual',headers=headers,json=dict(action=action)).get_json()
                assert result['kind']=='denied'
    with ports['modeling_store'].locked():
        assert ports['modeling_store'].ids()==[]


def test_missing_editor_authority_returns_unavailable(tmp_path):
    agent,ports=assembled(tmp_path)
    app=Flask(__name__)
    register(app,agent,object())
    with app.test_client() as http:
        assert http.post('/modeling/manual',json=dict(action='list')).get_json()['kind']=='unavailable'
