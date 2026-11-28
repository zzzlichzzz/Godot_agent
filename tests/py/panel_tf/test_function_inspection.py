import hashlib
import json

import pytest

from tests.py.panel_tf.test_qwen_turn import setup
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def test_version_badge_requires_two_comparable_delivered_hashes(client,cold_tf6,monkeypatch):
    app,cid,post=setup(client,cold_tf6,monkeypatch);refs=app.extensions['native_references']
    for saved,stale in [(None,False),('',False),('legacy',False),(refs.routes.PROMPT_HASH.upper(),False),
                        (hashlib.sha256(b'previous').hexdigest(),True),(refs.routes.PROMPT_HASH,False)]:
        refs.routes.chat_store.update_chat(str(client[2]),cid,primed=True,prompt_hash=saved)
        row=next(c for c in post('/chats/list').json['chats'] if c['id']==cid)
        assert row['prompt_stale'] is stale


@pytest.mark.parametrize('shape,corrected',[('object',True),('array',True),('plan',False)])
def test_bad_action_name_can_be_corrected_once(client,cold_tf6,monkeypatch,shape,corrected):
    import parser_base
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    app,cid,post=setup(client,cold_tf6,monkeypatch);before=physical(client[1]);sent=[]
    inner={'action':'create_file','path':'res://wrong.gd','content':'bad'}
    bad={'object':{'action':inner}, 'array':[inner], 'plan':{'action':'plan','steps':[{'action':[inner]}]}}[shape]
    def send(_,prompt,**kw):
        sent.append(prompt)
        raw=json.dumps({'action':'list_files'} if corrected and len(sent)==2 else bad)
        action,_=parser_base.parse_action_json(raw)
        parser_base._strip_done_marker('```agent_action\n'+raw+'\n```\n===DONE===')
        return dict(action=action,text='')
    monkeypatch.setattr(BrowserBackend,'send',send)
    response=post('/chat',chat_id=cid,prompt='Проверь проект')
    assert response.status_code==200,response.json
    assert len(sent)==2 and 'wrong.gd' not in sent[-1] and physical(client[1])==before
    assert response.json['state']==('pending_read' if corrected else 'final')
    if corrected:assert response.json['read_request']['action']=={'action':'list_files'}
    else:assert not response.json.get('read_request') and not response.json['pending_confirmation']


def test_one_approved_function_inspection(client,cold_tf6,monkeypatch):
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    app,cid,post=setup(client,cold_tf6,monkeypatch);root=client[1]
    (root/'hero.gd').write_text('class_name Hero\nvar health = 100\nconst LIMIT = 10\nvar ignored = 1\n'
        'func hit(ignored):\n\thealth -= min(ignored, LIMIT)\n\trefresh()\nfunc refresh():\n\tpass\n','utf8')
    (root/'caller.gd').write_text('extends Hero\nfunc apply(other):\n\tself.hit(1)\n\tother.hit(2)\n','utf8')
    sent=[];action=dict(action='inspect_function',path='res://hero.gd',name='hit')
    def send(_,prompt,**kw):
        sent.append(prompt);return dict(action=action if len(sent)==1 else None,text='Готово.')
    monkeypatch.setattr(BrowserBackend,'send',send);before=physical(root)
    r=post('/chat',chat_id=cid,prompt='Расскажи о hit');assert r.status_code==200,r.json
    ticket=r.json['read_request'];assert ticket['action']==action and len(sent)==1
    r=post('/chat/read/decision',chat_id=cid,request_id=ticket['id'],approved=True)
    assert r.json['state']=='final' and len(sent)==2 and physical(root)==before
    data=json.loads(sent[-1].split('Результат чтения:\n')[-1])[0];card=data['function_context']
    assert 'health -=' in card['body'] and 'func refresh' not in card['body']
    assert {r['name'] for r in card['members']}=={'health','LIMIT','refresh'}
    assert any(r['path']=='res://caller.gd' and r['line']==3 and r['confidence']=='proven' for r in data['usages'])
    assert any(r['path']=='res://caller.gd' and r['line']==4 and r['confidence']=='probable' for r in data['usages'])
