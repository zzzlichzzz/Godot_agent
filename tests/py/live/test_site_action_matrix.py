"""Drive every panel action through each site's chat. Only the model transport is replayed."""
import json
import uuid

import pytest

from tests.py.panel_tf.test_bug014_chat_turn import _setup_browser_chat
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.panel_tf.test_site_receipts import URLS
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import DATA, client, physical


def actions():
    reads=dict(list_files={}, read_file=dict(path='res://hero.gd'), read_function=dict(path='res://hero.gd',names=['hit']),
               list_scene=dict(path='res://level.tscn'),lint_scene=dict(path='res://level.tscn'),search_project=dict(query='MAX_HEALTH'),
               ask_librarian=dict(query='hero hit'), gather_context=dict(sections=['project']),
               find_symbol_usages=dict(kind='function',old_name='hit'), inspect_function=dict(name='hit',path='res://hero.gd'),
               analyze_rename=dict(kind='function',old_name='hit',new_name='hurt'))
    files={c['id']:c['action'] for c in DATA['cases']};create=files['create']
    writes=[files[k] for k in ('create','patch','move','transaction','rename-node','reparent-node','delete-node')]+[
        dict(action='rename_file',path='res://hero.gd',dest='res://player.gd'),
        dict(action='rename_symbol',kind='function',old_name='hit',new_name='hurt',declaration='res://hero.gd:6:6'),
        dict(action='plan',steps=[create]), dict(action='project_command',command=dict(type='atomic_files',operations=[create])),
        dict(action='create_scene',scene='res://new.tscn',root=dict(type='Node2D',name='Test'),operations=[]),
        dict(action='edit_scene',scene='res://level.tscn',operations=[dict(op='add_node',parent='.',name='Pin',type='Marker2D')]),
        dict(action='edit_resource',resource='res://mat.tres',operations=[dict(op='set_property',target=[],property='roughness',value=dict(type='float',value=.5))]),
        dict(action='edit_project_settings',operations=[dict(op='add_input_action',name='matrix_test',deadzone=.2)])]
    return reads,writes


@pytest.mark.needs_live
@pytest.mark.parametrize('site',URLS)
def test_all_actions_on_site(client,cold_tf6,monkeypatch,site):
    http,headers,state,root,app=_setup_browser_chat(client,cold_tf6,monkeypatch,site)
    from python.modules.assistant.shared.read_actions import READ_ACTIONS
    from python.modules.assistant.write.operations.turn import WRITE
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    import parser_base
    refs=app.extensions['native_references'];cid=refs.state.STATE['current_chat_id'];url=URLS[site]
    app.extensions['godot_session'].gateway.current_driver().current_url=url
    refs.routes.chat_store.update_chat(str(state),cid,url=url)
    (root/'mat.tres').write_bytes(b'[gd_resource type="StandardMaterial3D" format=3 uid="uid://cyncsb"]\n\n[resource]\nroughness = 0.8\n')
    before=physical(root); reads,writes=actions();calls=[];responses=[]
    assert set(reads)==set(READ_ACTIONS) and {a['action'] for a in writes}==WRITE
    def send(self,prompt,prefer_url,**kw):
        assert prefer_url==url;calls.append(prompt);item=responses.pop(0)
        if isinstance(item,str):return dict(text=item,action=None)
        raw=json.dumps(item);act,error=parser_base.parse_action_json(raw);assert not error
        parser_base._strip_done_marker('```agent_action\n'+raw+'\n```\n===DONE===')
        return dict(text='',action=act)
    monkeypatch.setattr(BrowserBackend,'send',send)
    def post(path,**kw):
        kw.setdefault('chat_id',cid)
        r=http.post(path,headers=headers,json=dict(panel_body(app,state,**kw),allow_addons=False,allow_self_edit=False))
        assert r.status_code==200,(name,r.json);return r.json
    for name,args in reads.items():
        responses.extend([dict(action=name,**args),'Прочитано.']);ticket=post('/chat',prompt=name)['read_request']
        assert ticket['action']['action']==name
        final=post('/chat/read/decision',request_id=ticket['id'],approved=True)
        result=json.loads(calls[-1].split('Результат чтения:\n')[-1]);assert result and all('error' not in r for r in result),(name,result)
        assert final['response']=='Прочитано.' and not responses and physical(root)==before
    for action in writes:
        name=action['action'];responses.extend([action,'Готово.']);preview=post('/chat',prompt=name)
        assert preview['state']=='pending_confirmation' and physical(root)==before,(name,preview)
        receipt=post('/chat/confirm_action',approved=True);changed=physical(root)
        actual={'res://'+p for p in before.keys()|changed.keys() if before.get(p)!=changed.get(p)}
        assert actual and actual==set(receipt['changed_paths']),(name,actual,receipt)
        ticket=receipt['continuation_request']
        assert post('/chat/continue',**ticket,turn_id=uuid.uuid4().hex)['answer']=='Готово.' and not responses
        facts=json.loads(calls[-1].splitlines()[1])
        assert len(facts)==1 and facts[0]['state']=='COMMITTED'
        assert physical(root)==changed
        assert post('/chat/rollback')['state']=='ROLLED_BACK' and physical(root)==before
