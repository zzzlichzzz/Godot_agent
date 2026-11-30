"""Model spelling variants must lead to the same ticket or preview, never an implicit apply."""
import json

import pytest

from .test_model_command_feedback import conversation
from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def fenced(label, obj):
    return '```'+label+'\n'+json.dumps(obj,ensure_ascii=False)+'\n```\n===DONE==='


@pytest.mark.parametrize('label,field',[('action','action'),('action_agent','agent_action'),('agent_action','action_agent')])
def test_same_read_ticket_for_explicit_spellings(label,field,client,cold_tf6,monkeypatch):
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[fenced(label,{field:'list_files','max_entries':2})])
    r=post('/chat',prompt='Покажи файлы',max_turns=1)
    assert r.status_code==200 and r.json.get('read_request'),r.json
    assert r.json['read_request']['action']=={'action':'list_files','max_entries':2}
    assert len(sent)==1 and session.pending is None


@pytest.mark.parametrize('field',['action','agent_action','action_agent'])
@pytest.mark.parametrize('paths',[['res://hero.gd'],['res://hero.gd','res://enemy.gd']])
def test_read_paths_spellings_keep_the_same_ticket(field,paths,client,monkeypatch):
    from python.channels.http.app import create_app
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    import api_backend
    _,project,state=client;state.mkdir(exist_ok=True)
    token='SYNTHETIC-READ-SPELLINGS-TOKEN';(state/'godot_agent_token.txt').write_text(token,'utf-8')
    app=create_app(project,state,native_routes=True)
    raw=fenced('agent_action',{field:'read_file','paths':paths})
    monkeypatch.setattr(api_backend.ApiBackend,'send',lambda *a,**kw:{'raw':raw,'finish_reason':'stop'})
    before=physical(project)
    r=app.test_client().post('/chat',json={'prompt':'Прочитай файлы','max_turns':1},headers={'X-Agent-Token':token})
    assert r.status_code==200 and r.json.get('read_request'),r.json
    assert r.json['read_request']['action']=={'action':'read_file','paths':paths}
    assert physical(project)==before


@pytest.mark.parametrize('selected',[
    {'action':'list_files'},
    {'agent_action':'read_file','path':'res://other.gd'},
    {'agent_action':'read_file','path':'res://hero.gd','extra':True},
])
def test_alias_normalization_does_not_replace_a_different_selection(selected,cold_tf6):
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify
    raw=fenced('agent_action',{'agent_action':'read_file','paths':['res://hero.gd']})
    result=classify('api',None,raw,raw,selected,parser_base)
    assert result[2] is None and result[3]=='action differs from terminal block'


def test_write_alias_preserves_literal_file_content(client,cold_tf6,monkeypatch):
    content='{"action_agent":"literal data"}'
    proposal={'action_agent':'transaction','operations':[{'agent_action':'create_file','path':'res://sample.txt','content':content}]}
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[fenced('action',proposal)])
    before=physical(client[1]);r=post('/chat',prompt='Подготовь файл',max_turns=1)
    assert r.status_code==200 and r.json.get('pending_confirmation'),r.json
    assert content in str(r.json['preview']['diffs'][0]) and physical(client[1])==before


@pytest.mark.parametrize('kind',['plan','project_command'])
def test_nested_aliases_match_the_action_seen_by_the_judge(kind,cold_tf6):
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify, judgment_frame
    literal='{"action_agent":"literal"}'
    def body(field,nested):
        step={nested:'create_file','path':'res://a.txt','content':literal}
        if kind=='plan': return {field:kind,'steps':[step]}
        return {field:kind,'command':{'type':'atomic_files','operations':[step]}}
    raw=fenced('action_agent',body('agent_action','action_agent'))
    judged,_=judgment_frame(raw)
    _,shown,action,error,literal_report=classify('api',None,raw,raw,None,parser_base)
    assert not shown and not literal_report and error is None
    assert action==body('action','action')==parser_base.parse_action_json(parser_base.split_net_text_and_action(judged)[1])[0]
    # A different already selected action is not replaced by normalization.
    assert classify('api',None,raw,raw,{'action':'list_files'},parser_base)[2] is None


def test_aliased_proposal_keeps_its_named_file_body(client,cold_tf6,monkeypatch):
    literal='{"action_agent":"list_files"}'
    raw=('```action\n{"action_agent":"create_file","path":"res://example.txt","content_ref":"BODY"}\n```\n'
         +'===BODY===\n'+literal+'\n===END_BODY===\n===DONE===')
    _,post,_=conversation(client,cold_tf6,monkeypatch,[raw]);before=physical(client[1])
    response=post('/chat',prompt='Подготовь пример',max_turns=1)
    assert response.status_code==200 and response.json.get('pending_confirmation'),response.json
    assert literal in str(response.json['preview']['diffs'][0]) and physical(client[1])==before


def test_api_judges_the_same_aliased_write_before_preview(client,monkeypatch):
    from python.channels.http.app import create_app
    from python.substrate.assistant.native_bindings import NativeBindings
    NativeBindings().register()
    import api_backend
    _,project,state=client;state.mkdir(exist_ok=True)
    token='SYNTHETIC-ALIAS-API-TOKEN';(state/'godot_agent_token.txt').write_text(token,'utf-8')
    app=create_app(project,state,native_routes=True)
    raw=fenced('action_agent',{'agent_action':'create_file','path':'res://api.txt','content':'exact bytes'})
    monkeypatch.setattr(api_backend.ApiBackend,'send',lambda *a,**kw:{'raw':raw,'finish_reason':'stop'})
    before=physical(project)
    r=app.test_client().post('/chat',json={'prompt':'Подготовь файл','max_turns':1},headers={'X-Agent-Token':token})
    assert r.status_code==200 and r.json.get('pending_confirmation'),r.json
    assert r.json['preview']['diffs'][0]['path']=='res://api.txt' and physical(project)==before


@pytest.mark.parametrize('raw',[
    '```action\n{"action_agent":"list_files"}\n```\nЭто был пример.\n===DONE===',
    '````markdown\n```action_agent\n{"action":"list_files"}\n```\n````\n===DONE===',
    '```action\n{"action":"list_files","action_agent":"create_file"}\n```\n===DONE===',
    '```action\n{"action_agent":"create_file","action_agent":"list_files"}\n```\n===DONE===',
])
def test_alias_examples_and_ambiguities_do_not_authorize_anything(raw,client,cold_tf6,monkeypatch):
    session,post,_=conversation(client,cold_tf6,monkeypatch,[raw]);before=physical(client[1]);r=post('/chat',prompt='Пример',max_turns=1)
    assert r.status_code in (200,422) and not r.json.get('read_request') and not r.json.get('preview'),r.json
    assert session.ticket is session.pending is None and physical(client[1])==before
