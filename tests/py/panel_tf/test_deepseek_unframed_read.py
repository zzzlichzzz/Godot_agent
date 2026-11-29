"""A rendered project query isn't an answer or permission to share its result."""
import json
import re

import pytest

from .test_bug014_chat_turn import _setup_browser_chat
from .test_deepseek_delivery import _body, _install_composer
from .tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.parametrize('prefix,field',[('','action'),('Проверю проект.\n','action'),('','action_agent')])
def test_plain_project_query_reaches_result_only_after_consent(client,cold_tf6,monkeypatch,prefix,field):
    http,headers,state,project,app=_setup_browser_chat(client,cold_tf6,monkeypatch)
    needle='example_query'; witness='RESULT_WITNESS_193'
    (project/'fixture.gd').write_text(f'# {needle} {witness}\n',encoding='utf-8')
    action=dict(action='search_project',query=needle,only_exts=['gd'],max_results=3)
    source=json.dumps(action).replace('"action":','"'+field+'":',1)
    rendered=source.replace('["gd"]','[lb]"gd"[rb]')
    def answer(prompt):
        if prompt.endswith('Найди пример'): text=prefix+rendered
        elif match:=re.search(r'^AGENT_READ [a-f0-9]{16}$',prompt,re.M): text=match[0]
        else:
            assert witness in prompt
            text='Найдено в fixture.gd.'
        return {'text':text,'actionRaw':None}
    composer=_install_composer(app,monkeypatch,'route',answer)
    composer.displayed_plain_text=prefix+source
    def post(route,**kw):return http.post(route,headers=headers,json=_body(app,state,**kw))
    before=physical(project);response=post('/chat',prompt='Найди пример')
    assert response.status_code==200 and response.json.get('read_request'),response.json
    ticket=response.json['read_request'];assert ticket['action']==action
    assert len(composer.submits)==2 and all(witness not in p for p in composer.submits)
    result=post('/chat/read/decision',request_id=ticket['id'],chat_id=ticket['chat_id'],approved=True)
    assert result.json['response']=='Найдено в fixture.gd.' and len(composer.submits)==3
    assert physical(project)==before


@pytest.mark.parametrize('action,answer,expected_sends', [
    ({'action':'read_file','path':'res://fixture.gd'},'Это был пример.',2),
    ({'action':'create_file','path':'res://new.gd','content':'pass'},None,1),
])
def test_unframed_example_cannot_open_a_ticket_or_preview(client,cold_tf6,monkeypatch,action,answer,expected_sends):
    http,headers,state,project,app=_setup_browser_chat(client,cold_tf6,monkeypatch)
    raw=json.dumps(action);before=physical(project)
    composer=_install_composer(app,monkeypatch,'route',lambda prompt:{'text':raw if prompt.endswith('Покажи пример') else answer,'actionRaw':None})
    composer.displayed_plain_text=raw
    r=http.post('/chat',headers=headers,json=_body(app,state,prompt='Покажи пример'))
    assert r.status_code==200 and r.json['state']=='final' and r.json['response']==(answer or raw),r.json
    assert 'read_request' not in r.json and not r.json['preview'] and len(composer.submits)==expected_sends
    assert physical(project)==before
