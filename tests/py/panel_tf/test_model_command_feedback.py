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
    (dict(action='seach_project',query='PRIVATE_FIXTURE'),'search_project',False),
    (dict(action='search_project',max_results='several',query='PRIVATE_FIXTURE'),'max_results',False),
    (dict(action='patch_file',path='res://hero.gd',search=42,replace='PRIVATE_FIXTURE'),'search',True),
    (dict(action='patch_file',path='res://hero.gd',search='PRIVATE_FIXTURE',replace='new'),'ровно один раз',True),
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


def test_two_unknown_names_end_only_this_turn(client,cold_tf6,monkeypatch):
    bad=dict(action='unavailable_fixture_operation',content='PRIVATE_FIXTURE')
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[bad,bad,'Другой ответ.'])
    before=physical(client[1]);r=post('/chat',prompt='Пример');assert r.status_code==422,r.json
    assert r.json['details']['source']=='model' and len(sent)==2 and 'PRIVATE_FIXTURE' not in sent[1]
    assert session.pending is None and session.ticket is None and physical(client[1])==before
    assert post('/chat',prompt='Следующий вопрос').json['response']=='Другой ответ.'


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
