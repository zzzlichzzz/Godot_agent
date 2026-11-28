"""A repair is a new model proposal, not permission to read or apply an old plan."""
import json

import pytest

from tests.py.panel_tf.test_qwen_turn import setup
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('scenario', ['read','incomplete-plan','repeat'])
def test_repair_then_next_turn(client,cold_tf6,monkeypatch,scenario):
    app,cid,post=setup(client,cold_tf6,monkeypatch)
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    import parser_base
    bad={'action':'read_file','ranges':[]};good={'action':'list_files','max_entries':1}
    unused={'action':'create_file','path':'res://unused.gd','content':'extends Node\n'}
    seq={'read':[bad,good],'repeat':[bad,bad],'incomplete-plan':[
        {'action':'plan','steps':[unused],'continues':True},good,good]}[scenario]
    responses=list(seq)+[None];sent=[];root=client[1];before=physical(root)
    def send(_,prompt,**kw):
        sent.append(prompt);action=responses.pop(0)
        if action is None:return dict(text='Следующий ответ.')
        raw=json.dumps(action);parsed,error=parser_base.parse_action_json(raw);assert not error
        parser_base._strip_done_marker('```agent_action\n'+raw+'\n```\n===DONE===')
        return dict(text='',action=parsed)
    monkeypatch.setattr(BrowserBackend,'send',send)
    r=post('/chat',chat_id=cid,prompt='Проверь проект');session=app.extensions['godot_session']
    assert len(sent)==len(seq) and session.pending is None and physical(root)==before
    if scenario=='repeat':
        assert r.status_code==422 and r.json['details']=={'source':'model'} and session.ticket is None
    else:
        assert r.status_code==200,r.json
        ticket=r.json['read_request'];assert ticket['action']==good
        assert post('/chat/read/decision',chat_id=cid,request_id=ticket['id'],approved=False).json['state']=='final'
    assert post('/chat',chat_id=cid,prompt='Другой вопрос').json['response']=='Следующий ответ.'
    assert not responses and physical(root)==before
