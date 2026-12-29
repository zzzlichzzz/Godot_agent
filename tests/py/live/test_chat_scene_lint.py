"""A request for lint can stay read-only, including for deliberately broken scene text."""
import json
import pytest

from tests.py.panel_tf.test_qwen_turn import setup
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client,physical


@pytest.mark.parametrize('candidate',[False,True])
def test_lint_reports_problems_without_modifying_scene(client,cold_tf6,monkeypatch,candidate):
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    app,cid,post=setup(client,cold_tf6,monkeypatch);_,root,_=client
    body='[gd_scene format=3]\n[node name="Root" type="Node"]\n[node name="Child" type="Node" parent="Missing"]\n[/node]\n';path='res://sample.tscn'
    if not candidate:(root/'sample.tscn').write_text(body,'utf-8')
    before=physical(root);calls=[]
    action=dict(action='lint_scene',path=path,content=body) if candidate else dict(action='lint_scene')
    def send(_,prompt,**kw):
        calls.append(prompt);return dict(text='Проверка.',action=action if len(calls)==1 else None)
    monkeypatch.setattr(BrowserBackend,'send',send)
    r=post('/chat',chat_id=cid,prompt='Проверь линтер сцен',editor_context={'schema_version':1,'scene':{'active':path}})
    assert r.status_code==200,r.json
    ticket=r.json['read_request'];assert ticket['action']['path']==path and len(calls)==1
    final=post('/chat/read/decision',chat_id=cid,request_id=ticket['id'],approved=True)
    assert final.json['state']=='final' and len(calls)==2
    data=json.loads(calls[-1].split('Результат чтения:\n')[1])[0]
    assert 'Missing' in str(data['problems']) and data['auto_fixable'] and 'fixed' not in data and physical(root)==before


def test_unsaved_scene_asks_for_path_without_blocking_chat(client,cold_tf6,monkeypatch):
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    app,cid,post=setup(client,cold_tf6,monkeypatch); replies=iter([{'action':'lint_scene'},None])
    monkeypatch.setattr(BrowserBackend,'send',lambda *a,**k:dict(text='Ответ.',action=next(replies)))
    r=post('/chat',chat_id=cid,prompt='Проверь сцену',editor_context={'schema_version':1,'scene':{'unsaved':True}})
    assert r.status_code==200 and r.json['state']=='final' and 'Укажите путь' in r.json['answer'] and 'read_request' not in r.json
    assert post('/chat',chat_id=cid,prompt='Продолжим').json['state']=='final'


def test_repeated_implicit_lint_shares_active_scene_only_once(client,cold_tf6,monkeypatch):
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    _,cid,post=setup(client,cold_tf6,monkeypatch);calls=[]
    def send(_,prompt,**kw):
        calls.append(prompt);return dict(text='Проверка.',action={'action':'lint_scene'})
    monkeypatch.setattr(BrowserBackend,'send',send)
    result=post('/chat',chat_id=cid,prompt='Проверь сцену',editor_context={'schema_version':1,'scene':{'active':'res://level.tscn'}}).json
    final=post('/chat/read/decision',chat_id=cid,request_id=result['read_request']['id'],approved=True).json
    assert final['state']=='final' and 'повторно' in final['answer'] and 'read_request' not in final
    assert sum('Результат чтения:\n' in prompt for prompt in calls)==1


@pytest.mark.needs_live
@pytest.mark.parametrize('limit',[1,3])
def test_invalid_scene_proposal_finishes_with_reason_and_next_turn_works(client,cold_tf6,monkeypatch,limit):
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    app,cid,post=setup(client,cold_tf6,monkeypatch);_,root,_=client;before=physical(root)
    bad=dict(action='edit_scene',scene='res://level.tscn',operations=[dict(op='add_node',parent='Missing',name='Pin',type='Node')]);calls=[]
    def send(_,prompt,**kw):calls.append(prompt);return dict(text='Проверю.',action=bad if len(calls)<=(1 if limit==1 else 2) else None)
    monkeypatch.setattr(BrowserBackend,'send',send)
    r=post('/chat',chat_id=cid,prompt='Подготовь изменение',max_turns=limit)
    assert r.status_code==200 and r.json['state']=='final' and 'invalid_parent' in r.json['answer'],r.json
    assert not r.json['pending_confirmation'] and physical(root)==before
    assert len(calls)==(1 if limit==1 else 2)
    if limit>1:assert 'invalid_parent' in calls[1] and 'lint_scene' in calls[1]
    state=cold_tf6[2];row=json.loads((state/'agent_turn_timings.json').read_text('utf8'))[-1]
    assert row['native_code']=='invalid_parent' and row['structural_action']=='edit_scene' and row['outcome']=='final'
    assert row['failure_stage'] == 'editor'
    assert post('/chat',chat_id=cid,prompt='Продолжим').json['state']=='final'
    assert 'failure_stage' not in json.loads((state/'agent_turn_timings.json').read_bytes())[-1]
