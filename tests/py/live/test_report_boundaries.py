"""A report quoting an action must remain a single, visible browser reply."""
from types import SimpleNamespace

import pytest

from .test_qwen_choice import bind_local_qwen
from .test_qwen_rename_report import SINGLE
from .test_studio_conversation import local_studio
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


@pytest.mark.needs_live
@pytest.mark.parametrize('local_studio',[{'https://chat.qwen.ai/*':SINGLE}],indirect=True)
@pytest.mark.parametrize('example', ['`{"action":"list_files"}`',
    '```agent_action\n{"action":"read_file","path":"res://hero.gd"}\n```\nТак выглядел запрос.'])
def test_ordinary_report_never_triggers_a_continuation(local_studio,client,cold_tf6,monkeypatch,example):
    http,headers,state,_,(_,_,app)=cold_tf6; d=local_studio
    bind_local_qwen(app,d,monkeypatch)
    def post(path,**kw):return http.post(path,headers=headers,json=dict(panel_body(app,state,**kw),allow_addons=False,allow_self_edit=False))
    cid=post('/chats/new',site_id='qwen').json['current_id'];before=physical(client[1]); text='Итог проверки:\n'+example
    d.execute_script('''const el=document.querySelector('textarea'), submit=el.onkeydown;
      el.onkeydown=function(e){submit.call(el,e);network=arguments[1] || window.summary;
        document.querySelector('.qwen-chat-message-assistant:last-child .qwen-markdown').innerText=network};
      window.summary=arguments[0];''',text+'\n===DONE===')
    response=post('/chat',chat_id=cid,prompt='Расскажи результат проверки').json
    assert response.get('state')=='final' and response['response']==text,response
    assert '"action"' in response['answer'] and 'предлагает действие' not in response['answer']
    assert 'read_request' not in response and d.execute_script('return sends')==1
    assert physical(client[1])==before


@pytest.mark.needs_live
@pytest.mark.parametrize('site',['deepseek','aistudio'])
def test_rendered_examples_remain_distinct_from_terminal_proposal(local_studio,cold_tf6,site):
    import parser_base
    from python.substrate.llm.parsers import ai_parser, deepseek_parser
    from python.substrate.llm.parsers.panel_frame import classify
    d=local_studio;d.get('about:blank')
    js,root=(ai_parser.JS_EXTRACT_LAST_ANSWER,'<div data-turn-role="Model">') if site=='aistudio' else (deepseek_parser.JS_EXTRACT,'<div class="ds-markdown">')
    def block(name,label='agent_action',field='action'):
        code='<pre><code class="language-'+label+'">{"'+field+'":"'+name+'"}</code></pre>'
        return '<ms-code-block data-test-language="'+label+'">'+code+'</ms-code-block>' if site=='aistudio' else code
    def deliver(body):
        d.execute_script('document.body.innerHTML=arguments[0]',root+body+'</div>');f=d.execute_script(js)
        action,error=parser_base.parse_action_json(f['actionRaw']) if f['actionRaw'] else (None,None)
        if error: action={'action':'parse_error','raw':f['actionRaw'],'error':error}
        return classify(site,SimpleNamespace(accepted_frame=f),f['text'],f['text'],action,parser_base)
    _,text,action,error,literal=deliver(block('list_files')+block('gather_context')+'<p>Примеры из отчёта.</p>')
    assert literal and action is error is None and 'list_files' in text and 'gather_context' in text
    _,_,action,error,literal=deliver(block('list_files')+'<p><strong>===DONE===</strong></p>')
    assert not literal and error is None and action=={'action':'list_files'}
    for label,field in [('action','action_agent'),('action_agent','agent_action')]:
        html=block('list_files',label,field)
        _,_,action,error,literal=deliver(html+'<p>===DONE===</p>')
        assert not literal and error is None and action=={'action':'list_files'}
        _,_,action,_,_=deliver('<blockquote>'+html+'</blockquote><p>===DONE===</p>')
        assert action is None
    if site=='aistudio':
        def fallback(body):
            d.execute_script('document.body.innerHTML=arguments[0]',root+body+'</div>')
            frame=ai_parser.AiStudioParser().extract_raw_fallback(d)
            return classify(site,SimpleNamespace(accepted_frame=frame),frame['text'],frame['text'],None,parser_base)
        assert fallback(html+'<p>===DONE===</p>')[2]=={'action':'list_files'}
        quoted='<blockquote>```action_agent\n{"agent_action":"list_files"}\n```\n</blockquote>'
        assert fallback(quoted+'<p>===DONE===</p>')[2] is None


@pytest.mark.needs_live
def test_unlabelled_deepseek_query_needs_matching_plain_paragraphs(local_studio,cold_tf6):
    from python.substrate.llm.parsers.deepseek_parser import JS_EXTRACT
    from python.substrate.llm.parsers.deepseek_plain_query import candidate
    d=local_studio;d.get('about:blank')
    raw='{"action":"search_project","query":"[lb]","only_exts":["gd"]}'
    def display(html):
        d.execute_script('document.body.innerHTML=arguments[0]', '<div class="ds-markdown">'+html+'</div>')
        return d.execute_script(JS_EXTRACT)
    frame=display('<p>Проверю проект.</p><p>'+raw+'</p>')
    assert candidate(d,frame)=={'action':'search_project','query':'[lb]','only_exts':['gd']}
    for html in ('<blockquote>'+raw+'</blockquote>','<table><tr><td>'+raw+'</td></tr></table>',
                 '<pre><code>'+raw+'</code></pre>','<p>'+raw+'</p><p>Это пример.</p>'):
        assert candidate(d,display(html)) is None
    assert candidate(d,frame) is None  # The visible answer changed after extraction.
