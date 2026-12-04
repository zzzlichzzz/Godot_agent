"""Provider matrix: only the web transport is substituted; consent and disk are real."""
import json

import pytest

from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical

URLS={'aistudio':'https://aistudio.google.com/prompts/saved', 'deepseek':'https://chat.deepseek.com/a/chat/s/saved',
      'qwen':'https://chat.qwen.ai/c/saved','kimi':'https://www.kimi.ai/chat/saved',
      'arena':'https://arena.ai/c/saved','arena_battle':'https://arena.ai/c/battle'}


@pytest.mark.parametrize('site', URLS)
def test_approved_read_then_transaction_and_continuation_read_needs_consent(client,cold_tf6,monkeypatch,site):
    http,headers,state,root,app=_setup_browser_chat(client,cold_tf6,monkeypatch,site)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    from python.substrate.llm.browser.sites import list_sites
    assert set(URLS)=={s['id'] for s in list_sites() if s['builtin']}
    refs=app.extensions['native_references']; cid=refs.state.STATE['current_chat_id'];url=URLS[site]
    driver=app.extensions['godot_session'].gateway.current_driver();driver.current_url=url
    refs.routes.chat_store.update_chat(str(state),cid,url=url)
    def post(path,**kw):return http.post(path,headers=headers,json=dict(panel_body(app,state,**kw),allow_addons=False,allow_self_edit=False))
    before=physical(root);path='res://changed.gd';content='extends Node\n# private body\n'
    replies=iter([dict(action='list_files',max_depth=1),dict(action='transaction',operations=[dict(action='create_file',path=path,content=content)]),
                  dict(action='read_file',path='res://hero.gd')]);calls=[]
    def send(self,prompt,prefer_url,**kwargs):
        calls.append((prefer_url,prompt));return dict(text='',action=next(replies))
    monkeypatch.setattr(BrowserBackend,'send',send)
    read=post('/chat',chat_id=cid,prompt='проверь и создай файл').json['read_request']
    assert len(calls)==1 and physical(root)==before
    preview=post('/chat/read/decision',chat_id=cid,approved=True,request_id=read['id']).json
    assert preview.get('pending_confirmation'), preview
    assert 'res://hero.gd' in calls[1][1] and physical(root)==before
    receipt=post('/chat/confirm_action',chat_id=cid,approved=True).json
    assert receipt['state']=='COMMITTED' and path in receipt['message']
    ticket=receipt['continuation_request'];assert physical(root)==dict(before,**{'changed.gd':content.encode()})
    assert post('/chat/continue',**dict(ticket,chat_id='another')).status_code==409
    continued=post('/chat/continue',**ticket).json
    assert continued['read_request']['action']['path']=='res://hero.gd'
    assert not continued.get('pending_confirmation') and physical(root)==dict(before,**{'changed.gd':content.encode()})
    assert len(calls)==3 and all(target==url for target,_ in calls)
    facts=json.loads(calls[-1][1].split('Confirmed steps (metadata only; no file contents):',1)[1].splitlines()[0])
    assert facts[0]['operation']=='transaction' and facts[0]['paths']==[path]
    assert 'private body' not in calls[-1][1]
    assert post('/chat/continue',**ticket).status_code==409 and len(calls)==3
    denied=post('/chat/read/decision',chat_id=cid,approved=False,
                request_id=continued['read_request']['id']).json
    assert denied['state']=='final' and 'Ранее подтверждённые изменения сохранены' in denied['answer']
    assert physical(root)==dict(before,**{'changed.gd':content.encode()})
    assert post('/chat/rollback').json['state']=='ROLLED_BACK' and physical(root)==before
