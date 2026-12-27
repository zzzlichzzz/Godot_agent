"""The panel corrects representation, never the intended file or operation."""
import json

import pytest

from tests.py.panel_tf.test_qwen_turn import setup
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def conversation(client,cold,monkeypatch,answers):
    app,cid,post=setup(client,cold,monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    import parser_base
    sent=[]
    def send(_,prompt,**kw):
        sent.append(prompt);value=answers.pop(0)
        if isinstance(value,str):return dict(text=value,action=None)
        raw=json.dumps(value);action,error=parser_base.parse_action_json(raw);assert not error
        parser_base._strip_done_marker('```agent_action\n'+raw+'\n```\n===DONE===')
        return dict(text='',action=action)
    monkeypatch.setattr(BrowserBackend,'send',send)
    return app.extensions['godot_session'],lambda url,**kw:post(url,chat_id=cid,**kw),sent


def test_exact_read_limits_use_one_send_and_the_same_approved_arguments(client,cold_tf6,monkeypatch):
    action=dict(action='read_file',path='res://hero.gd',start_line='2',end_line='2')
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[action,'Получил строку.'])
    r=post('/chat',prompt='Покажи строку',max_turns=1)
    assert r.status_code==200,r.json
    ticket=r.json['read_request'];assert len(sent)==1 and session.pending is None
    assert (ticket['action']['start_line'],ticket['action']['end_line'])==(2,2)
    r=post('/chat/read/decision',request_id=ticket['id'],approved=True)
    assert r.json['state']=='final' and len(sent)==2
    got=json.loads(sent[-1].split('Результат чтения:\n')[-1])[0]
    assert got['content'].strip()==(client[1]/'hero.gd').read_text('utf8').splitlines()[1].strip()


@pytest.mark.parametrize('first,hint,write',[
    # Two errors remain a model correction; one-error consent is tested separately.
    (dict(action='searchh_porject',query='PRIVATE_FIXTURE'),'search_project',False),
    (dict(action='search_project',max_results='several',query='PRIVATE_FIXTURE'),'max_results',False),
    (dict(action='patch_file',path='res://hero.gd',search=42,replace='PRIVATE_FIXTURE'),'search',True),
    (dict(action='patch_file',path='res://hero.gd',search='PRIVATE_FIXTURE',replace='new'),'ровно один раз',True),
    (dict(action='transaction',operations=[dict(action='create_file',path='res://notes.gd',content='extends Node\nfunc PRIVATE_FIXTURE()\n\tpass\n')]),'строка 2: добавь двоеточие',True),
    (dict(action='plan',steps=[dict(action='create_file',path='res://unused.gd',content='PRIVATE_FIXTURE'),
                               dict(action='move_file',path='res://hero.gd')]),'dest',True),
])
def test_feedback_then_new_proposal_still_needs_consent(client,cold_tf6,monkeypatch,first,hint,write):
    good=(dict(action='create_file',path='res://notes.txt',content='OK') if write else dict(action='list_files',max_entries=1))
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[first,good]);before=physical(client[1])
    r=post('/chat',prompt='Проверь предложение');assert r.status_code==200,r.json
    assert len(sent)==2 and hint in sent[1] and 'PRIVATE_FIXTURE' not in sent[1]
    if first['action']=='plan':assert '2' in sent[1] and [d['path'] for d in r.json['preview']['diffs']]==['res://notes.txt']
    if write:assert r.json['pending_confirmation'] and session.ticket is None
    else:assert r.json['read_request']['action']==good and session.pending is None
    assert physical(client[1])==before


def test_scene_operation_typo_gets_one_reproposal_before_consent(client,cold_tf6,monkeypatch):
    project=client[1]
    (project/'editable.tscn').write_bytes(
        b'[gd_scene format=3]\n\n[node name="Root" type="Node2D"]\n')
    bad=dict(action='edit_scene',scene='res://editable.tscn',operations=[
        dict(op='add_nod',parent='.',name='Marker',type='Marker2D')])
    corrected=dict(action='edit_scene',scene='res://editable.tscn',operations=[
        dict(op='add_node',parent='.',name='Marker',type='Marker2D')])
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[bad,corrected])
    before=physical(project)
    response=post('/chat',prompt='Добавь Marker2D в сцену',max_turns=3)
    assert response.status_code==200 and response.json.get('pending_confirmation'),response.json
    assert len(sent)==2 and 'Проверь только поле op' in sent[1] and 'add_node' in sent[1]
    assert response.json['preview']['diffs'][0]['path']=='res://editable.tscn'
    assert 'name="Marker"' in response.json['preview']['diffs'][0]['after']
    assert session.ticket is None and physical(project)==before


def test_two_unknown_names_end_only_this_turn(client,cold_tf6,monkeypatch):
    bad=dict(action='unavailable_fixture_operation',content='PRIVATE_FIXTURE')
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[bad,bad,'Другой ответ.'])
    before=physical(client[1]);r=post('/chat',prompt='Пример');assert r.status_code==422,r.json
    assert r.json['details']['source']=='model' and len(sent)==2 and 'PRIVATE_FIXTURE' not in sent[1]
    assert session.pending is None and session.ticket is None and physical(client[1])==before
    assert post('/chat',prompt='Следующий вопрос').json['response']=='Другой ответ.'


def test_rejected_transaction_after_consent_explains_both_attempts(client,cold_tf6,monkeypatch):
    bad=dict(action='transaction',operations=[dict(action='patch_file',path='res://missing.gd',search='PRIVATE_FIXTURE',replace='OK')])
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[dict(action='list_files'),bad,bad]);before=physical(client[1])
    ticket=post('/chat',prompt='Исправь скрипт').json['read_request']
    response=post('/chat/read/decision',request_id=ticket['id'],approved=True)
    assert response.status_code==422 and len(sent)==3,response.json
    for message in (sent[-1],response.json['error']):
        assert 'patch_file' in message and 'не существует' in message and 'PRIVATE_FIXTURE' not in message
    assert session.ticket is session.pending is None and physical(client[1])==before


@pytest.mark.parametrize('label',['agent_actionКопироватьСкачать\n','Проверю проект.```agent_action\n'])
def test_ambiguous_renderer_requests_reformat_before_read(label,client,cold_tf6,monkeypatch):
    rendered='Предложение:\n'+label+'{"action":"list_files"}\n'+('```\n' if '```' in label else '')+'Пояснение.'
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[rendered,dict(action='list_files')]);before=physical(client[1])
    response=post('/chat',prompt='Проверь проект')
    assert response.status_code==200 and response.json.get('read_request'),response.json
    assert len(sent)==2 and '```agent_action' in sent[1] and session.pending is None
    assert physical(client[1])==before


def test_judge_reports_the_rejected_field_in_single_and_ranked_answers(tmp_path):
    from python.runtime.bootstrap import default_ports
    root=tmp_path/'project';root.mkdir()
    judge=default_ports(str(root),'test',state_dir=tmp_path/'state')['librarian']
    action=dict(action='patch_file',path='res://hero.gd',search=42,replace='PRIVATE_FIXTURE')
    text='```agent_action\n'+json.dumps(action)+'\n```\n===DONE==='
    key,chosen,_,ranked=judge.select([(0,text),(1,'Ответ.\n===DONE===')]);assert key==1 and chosen.startswith('Ответ.')
    for result in (ranked[0][1],judge.judge(text)):
        assert not result['acceptable'] and result['action']==action
        finding=result['blocking'][0];assert finding['category']=='schema' and 'search' in finding['message'] and 'PRIVATE_FIXTURE' not in finding['message']


def test_detached_file_body_is_part_of_a_proposal_only_with_its_exact_boundary(cold_tf6):
    # The real HTTP composition installs the native parser's module aliases.
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.panel_frame import classify
    action=dict(action='create_file',path='res://notes.txt',content='Hello')
    start='```agent_action\n{"action":"create_file","path":"res://notes.txt","content_ref":"NOTE"}\n```\n'
    for tail,accepted in [('===NOTE===\nHello\n===END_NOTE===\n===DONE===',True),
                          ('===NOTE===\nHello\n===END_NOTE===\nПример из отчёта.\n===DONE===',False),
                          ('===OTHER===\nHello\n===END_OTHER===\n===DONE===',False)]:
        raw=start+tail
        _,shown,result,error,literal=classify('api',None,raw,raw,action,parser_base)
        assert error is None and literal is not accepted
        if accepted:assert result==action
        else:assert result is None and shown==raw


def test_browser_legacy_scoring_and_parse_errors_do_not_kill_the_chat(client,cold_tf6,monkeypatch):
    app,cid,post=setup(client,cold_tf6,monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    import parser_base
    original=parser_base.parse_action_json
    body='{"action":"project_command","command":{"type":"atomic_files","operations":1}}'
    raw='```agent_action\n'+body+'\n```\n===DONE==='
    calls=[]
    def send(_,prompt,**kw):
        calls.append(prompt)
        if len(calls)>1:return dict(text='Продолжим.',action=None)
        assert parser_base.select_best_answer_variant([('browser',raw)])[0]=='browser'
        parser_base._strip_done_marker(raw)
        action,error=parser_base.parse_action_json(body)
        assert action is None and error
        return dict(text='',action={'action':'parse_error','error':error})
    monkeypatch.setattr(BrowserBackend,'send',send)
    before=physical(client[1])
    result=post('/chat',chat_id=cid,prompt='Проверь.',max_turns=1)
    assert result.status_code==200 and result.json['state']=='final',result.json
    assert app.extensions['godot_session'].ticket is app.extensions['godot_session'].pending is None
    assert physical(client[1])==before and parser_base.parse_action_json is original
    assert post('/chat',chat_id=cid,prompt='Продолжим.').json['response']=='Продолжим.'
    assert parser_base.parse_action_json is original


def test_parser_callback_restored_without_swallowing_transport_failure(cold_tf6):
    from python.substrate.llm.parsers import parser_base
    from python.substrate.llm.parsers.response_safety import guarded_parser
    original=parser_base.parse_action_json
    with pytest.raises(TypeError,match='transport failure'):
        with guarded_parser(parser_base):
            assert parser_base.parse_action_json('{"action":"list_files"}')[0]['action']=='list_files'
            raise TypeError('transport failure')
    assert parser_base.parse_action_json is original
