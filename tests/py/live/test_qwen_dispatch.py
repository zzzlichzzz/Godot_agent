"""#43: one bound composer, one Enter, no later draft until the turn is resolved."""
import json
import socket
from threading import Event

import pytest

from .test_studio_conversation import local_studio, serve_document
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.transfer_t1.test_write import client as project_client, physical


HOME = 'https://chat.qwen.ai/'
PAGE = r'''<textarea class="message-input-textarea"></textarea>
<button aria-label="Regenerate" onclick="regens++">Regenerate</button>
<script>
const field=document.querySelector('textarea');window.mode='keep';window.sends=0;window.edits=0;window.regens=0;
document.oninput=()=>{edits++;
 if(mode==='reroute')history.pushState({},'', '/c/unrelated');
 if(mode==='replace')field.className='feedback';
};
document.onkeydown=e=>{
 if(e.key!=='Enter'||e.shiftKey)return;
 e.preventDefault(); sends++;
 if(mode==='keep')return;
 if(mode==='late'||mode==='twice'){
   const user=document.createElement('div');user.className='qwen-chat-message-user';user.innerText=field.value;
   document.body.append(user);history.pushState({},'', '/c/first');
   setTimeout(()=>field.value='',600);
 }else field.value='';
 if(mode==='timeout')return;
 if(mode==='route')history.pushState({},'', '/c/unrelated');
 if(mode==='twice')setTimeout(()=>history.pushState({},'', '/c/unrelated'),350);
 const turn=document.createElement('div');turn.className='qwen-chat-message-assistant';document.body.append(turn);
 turn.innerHTML='<div class="response-message-content"><div class="qwen-markdown"></div></div>';
 const block=turn.querySelector('.qwen-markdown');
 if(mode==='lost'||mode==='broken'){
   block.innerText='```agent_action\n{"action":"create_file","path":"res://part.gd","content":"extends Node"}\n```';
   if(mode==='lost')fetch('/api/v2/chat/completions',{method:'POST'}).catch(()=>{});
   else setTimeout(()=>turn.insertAdjacentHTML('beforeend','<div class="response-error">Network error. Please try again.</div>'),350);
   return;
 }
 block.innerText='completed\n===DONE===';
 turn.insertAdjacentHTML('beforeend','<div class="response-message-footer"><div class="qwen-chat-package-comp-new-action-control-icons"></div></div>');
};</script>'''

pytestmark = [pytest.mark.needs_live, pytest.mark.parametrize('local_studio', [{HOME+'*': PAGE}], indirect=True)]


@pytest.fixture
def debugger(local_studio):
    host, port = local_studio.capabilities['goog:chromeOptions']['debuggerAddress'].rsplit(':', 1)
    assert host in ('localhost', '127.0.0.1')
    return int(port), socket.getaddrinfo, socket.socket.connect


@pytest.fixture
def client(debugger, project_client, monkeypatch):
    # Keep the project fixture's socket ban except for this Chrome's CDP port.
    port, resolve, dial = debugger
    def lookup(host, service, *args, **kwargs):
        assert host in ('localhost', '127.0.0.1') and int(service) == port
        return resolve('127.0.0.1', port, *args, **kwargs)
    def local(sock, address):
        assert address == ('127.0.0.1', port)
        return dial(sock, address)
    monkeypatch.setattr(socket, 'getaddrinfo', lookup)
    monkeypatch.setattr(socket.socket, 'connect', local)
    return project_client


def connect(app, driver, monkeypatch):
    refs = app.extensions['native_references']
    with refs.scope():
        from python.substrate.llm.browser.backends import browser_backend
        from python.substrate.llm.parsers.qwen_delivery import QwenDelivery
    monkeypatch.setattr(refs.state, 'wait_driver', lambda *a, **kw: driver)
    monkeypatch.setattr(refs.routes, '_navigate', lambda _, url: driver.get(url) or True)
    monkeypatch.setattr(app.extensions['godot_session'].gateway, 'current_driver', lambda: driver)
    monkeypatch.setattr(browser_backend, 'wait_driver', lambda: driver)
    monkeypatch.setattr(QwenDelivery, 'INPUT_WAIT_TIMEOUT', .4)
    monkeypatch.setattr(QwenDelivery, 'TIMEOUT', 12)
    return QwenDelivery


@pytest.fixture
def chat(local_studio, cold_tf6, monkeypatch):
    http, headers, state, _, (_, _, app) = cold_tf6
    cls = connect(app, local_studio, monkeypatch)
    def post(path, **kw):
        body = dict(panel_body(app, state, **kw), allow_addons=False, allow_self_edit=False)
        return http.post(path, headers=headers, json=body)
    cid = post('/chats/new', site_id='qwen').json['current_id']
    return cid, post, app.extensions['godot_session'], cls


def test_only_one_visible_chat_composer(local_studio, chat):
    browser = local_studio
    cid, post, _, _ = chat
    browser.execute_script('window.start=document.body.innerHTML')
    for seq, change in enumerate((
        'document.querySelector("textarea").className="feedback"',
        'document.body.innerHTML="<div contenteditable=true></div>"',
        'document.body.insertAdjacentHTML("afterbegin", "<textarea id=chat-input></textarea>")',
        'document.querySelector("textarea").readOnly=true',
        'document.querySelector("textarea").closest("body").setAttribute("aria-hidden","true")',
    ), 1):
        browser.execute_script('document.body.innerHTML=start;'+change)
        result = post('/chat/live_input', chat_id=cid, seq=seq, text='секретный черновик').json
        assert not result['applied'] and browser.execute_script('return [edits,sends]') == [0,0], change
        assert not post('/browser/page_status', chat_id=cid).json['ready'], change
    browser.execute_script('document.body.removeAttribute("aria-hidden");document.body.innerHTML="<textarea placeholder=feedback></textarea>"')
    reply = post('/chat', chat_id=cid, prompt='тест 🎲')
    assert browser.execute_script('return [edits,sends]') == [0,0]
    assert reply.status_code == 503 and 'поле' in reply.json['error'].lower()


@pytest.mark.parametrize('mode', ['replace', 'reroute', 'route', 'twice'])
def test_changed_composer_or_route(local_studio, chat, mode):
    cid, post, session, _ = chat
    local_studio.execute_script('mode=arguments[0]', mode)
    reply = post('/chat', chat_id=cid, prompt='тест 🎲')
    expected = 0 if mode in ('replace','reroute') else 1
    assert local_studio.execute_script('return [sends,regens]') == [expected,0]
    assert reply.status_code == 409 and reply.json['kind'] == 'conflict', reply.json
    assert session.gateway._selection()['url'] == HOME
    assert session.ticket is None and session.pending is None


@pytest.mark.parametrize('mode', ['keep', 'timeout', 'lost', 'broken'])
def test_dispatch_unknown_keeps_late_drafts_local(local_studio, chat, client, monkeypatch, mode):
    cid, post, session, cls = chat
    monkeypatch.setattr(cls, 'TIMEOUT', 2.3)
    local_studio.execute_script('mode=arguments[0]', mode)
    reply = post('/chat', chat_id=cid, prompt='тест 🎲')
    assert session.ticket is None and session.pending is None and not (client[1]/'part.gd').exists()
    before = local_studio.execute_script('return [edits,field.value]')
    for seq, text in enumerate(('late', ''), 1):
        result = post('/chat/live_input', chat_id=cid, seq=seq, text=text).json
        assert not result['applied'] and result['reason'] == 'send_unresolved', (result, reply.json)
    assert local_studio.execute_script('return [sends,regens,edits,field.value]') == [1,0,*before]
    assert reply.status_code == 503 and reply.json['kind'] == 'unavailable', reply.json
    assert reply.json['details'] == {'retry_prompt':True}
    assert 'проверьте чат' in reply.json['error'].lower() and '0 повтор' not in reply.json['error']
    if mode == 'timeout': assert 'время' in reply.json['error'].lower()
    assert post('/browser/reload', chat_id=cid, seq=4).json['ok']
    assert post('/chat/live_input', chat_id=cid, seq=4, text='stale').json['reason'] == 'stale_seq'
    assert post('/chat/live_input', chat_id=cid, seq=5, text='новый\n🎲').json['applied']
    assert local_studio.execute_script('return [sends,field.value]') == [0,'новый\n🎲']


def test_delayed_clear_and_confirmed_first_route(local_studio, chat):
    cid, post, session, _ = chat
    local_studio.execute_script("mode='late'")
    reply = post('/chat', chat_id=cid, prompt='тест 🎲')
    assert reply.status_code == 200 and reply.json['response'] == 'completed', reply.json
    assert session.gateway._selection()['url'] == HOME+'c/first'
    assert post('/chat/live_input', chat_id=cid, text='new', seq=1).json['applied']
    assert local_studio.execute_script('return [sends,regens,field.value]') == [1,0,'new']


@pytest.mark.parametrize('event', ['tab', 'stop'])
def test_interrupted_after_enter(local_studio, chat, monkeypatch, event):
    cid, post, session, cls = chat
    driver = local_studio
    first = driver.current_window_handle
    other = next(h for h in driver.window_handles if h != first)
    driver.switch_to.window(other)
    driver.get(HOME)
    driver.execute_script("field.value='other'")
    driver.switch_to.window(first)
    original = cls.after_submit
    key = 'e'*32
    def interrupt(parser, browser, el):
        assert browser.execute_script('return sends') == 1
        if event == 'tab': browser.switch_to.window(other)
        else: assert session.turns.stop(key)
        return original(parser, browser, el)
    with monkeypatch.context() as patch:
        patch.setattr(cls, 'after_submit', interrupt)
        reply = post('/chat', chat_id=cid, prompt='check', turn_id=key)
    if event == 'tab':
        assert driver.current_window_handle == other
        assert driver.execute_script('return [edits,sends,field.value]') == [0,0,'other']
        driver.switch_to.window(first)
    else:
        assert reply.json['stopped'] and 'проверьте чат' in reply.json['error'].lower(), reply.json
    assert reply.status_code == 409 and reply.json['kind'] == 'conflict', reply.json
    assert session.ticket is None and session.pending is None
    assert post('/chat/live_input', chat_id=cid, seq=1, text='late').json['reason'] == 'send_unresolved'
    assert driver.execute_script('return [sends,regens,field.value.endsWith("check")]') == [1,0,True]
    driver.execute_script("mode='late'")
    retry = post('/chat', chat_id=cid, prompt='check', turn_id='f'*32)
    assert retry.status_code == 200 and retry.json['response'] == 'completed', retry.json
    assert post('/chat/live_input', chat_id=cid, seq=2, text='new').json['applied']
    assert driver.execute_script('return [sends,regens,field.value]') == [2,0,'new']


def test_stale_element_after_delivered_enter_never_retries(local_studio, chat, monkeypatch):
    from selenium.common.exceptions import StaleElementReferenceException
    from selenium.webdriver.remote.webelement import WebElement
    from selenium.webdriver.common.keys import Keys
    cid, post, session, _ = chat
    send = WebElement.send_keys
    def lost_ack(field, *keys):
        send(field, *keys)
        if keys == (Keys.ENTER,): raise StaleElementReferenceException('lost acknowledgement')
    monkeypatch.setattr(WebElement, 'send_keys', lost_ack)
    reply = post('/chat', chat_id=cid, prompt='check')
    assert local_studio.execute_script('return [sends,regens]') == [1,0]
    assert reply.status_code == 503 and reply.json['details'] == {'retry_prompt': True}, reply.json
    assert session.pending is None and session.ticket is None
    assert post('/chat/live_input', chat_id=cid, seq=1, text='late').json['reason'] == 'send_unresolved'


ENDPOINT = HOME+'api/v2/chat/completions'
ACTION = '```agent_action\n{"action":"create_file","path":"res://part.gd","content":"extends Node"}\n```\n===DONE==='
INVALID = '```agent_action\n{"action":"unknown"}\n```'
WIRE = '''
const [url,mode,action,invalid]=arguments;
window.votes=0;
document.onkeydown=e=>{
 if(e.key!=='Enter')return;
 e.preventDefault();sends++;field.value='';
 const turn=document.createElement('div');turn.className='qwen-chat-message-assistant';document.body.append(turn);
 const content='<div class="response-message-content"><div class="qwen-markdown"></div></div>';
 if(['cards','pair','second','singlecard','mismatchcard','offlinecards'].includes(mode)){
   turn.innerHTML='<div class="smrm-list"></div>';
   for(let i=0;i<2;i++){
     const el=document.createElement('div');el.className='smrm-card';turn.firstChild.append(el);
     el.innerHTML=content+'<div class="smrm-card__footer"><button class="smrm-card__prefer-btn">Prefer</button></div>';
     el.querySelector('.qwen-markdown').innerText=i?invalid:action;
     el.querySelector('button').onclick=()=>{votes++;turn.replaceChildren(el.firstChild);};
   }
 }else{
   turn.innerHTML=content+'<div class="response-message-footer"><div class="qwen-chat-package-comp-new-action-control-icons"></div></div>';
   turn.querySelector('.qwen-markdown').innerText=action;
 }
 if(mode==='alien')turn.className='unrelated';
 if(['alien','inline','old','offlinecards'].includes(mode))return;
 for(let i=0;i<(mode==='duplicate'?2:1);i++){
   fetch(url,{method:'POST'}).then(r=>r.text()).then(()=>{
     if(mode==='fresh'||mode==='mismatch')history.pushState({},'',mode==='fresh'?'/c/bound':'/c/unrelated');
   });
 }
};'''


def sse(text, status='finished', **fields):
    delta = dict(phase='answer', status=status, content=text)
    return 'data: '+json.dumps(dict(choices=[dict(delta=delta)], **fields))+'\n\n'


@pytest.mark.parametrize('mode', ['fresh','partial','cards','json','duplicate','two_ids','mismatch',
                                  'alien','inline','offlinecards','second','pair','singlecard','mismatchcard',
                                  'badend','badline','nocards','old','earlydone','unclosed','sseerror','badchoice'])
def test_only_complete_stream_on_bound_tab(local_studio, chat, client, mode, monkeypatch):
    cid, post, session, _ = chat
    driver = local_studio
    target = ENDPOINT+'?chat_id=bound'+('&chat_id=two' if mode=='two_ids' else '')
    text = sse(ACTION, 'typing') if mode in ('partial','cards') else sse('wire answer\n===DONE===')
    if mode in ('pair','second','mismatchcard','nocards'):
        text = (sse('different' if mode=='mismatchcard' else ACTION, response_id='a')+
                sse(INVALID, 'typing' if mode=='second' else 'finished', response_id='b'))
    if mode in ('badend','badline'):
        text = sse(ACTION)+'data: {"response_id":"b",'+('\n\n' if mode=='badline' else '')
    if mode == 'earlydone': text = 'data: [DONE]\n\n'+sse(ACTION)
    if mode == 'unclosed': text = sse(ACTION)[:-1]
    if mode == 'sseerror': text = sse(ACTION)+'event: error\ndata: {"message":"turn interrupted"}\n\n'
    if mode == 'badchoice': text = sse(ACTION)+'data: {"choices":false}\n\n'
    mime = 'application/json' if mode=='json' else 'text/event-stream'
    def stale_turn(url):
        started.set()
        assert release.wait(20)
        return sse(ACTION)
    started, release = Event(), Event()
    response = stale_turn if mode=='old' else '{}' if mode=='json' else text
    serve_document(driver, {ENDPOINT+'*': response}, resource_type='Fetch', mime=mime)
    driver.execute_script(WIRE, target, mode, ACTION, INVALID)
    if mode=='old':
        driver.execute_script("window.old=fetch(arguments[0],{method:'POST'}).then(r=>r.text())",target)
        assert started.wait(3)
        after = chat[3].after_submit
        def late(parser,browser,el):
            release.set()
            assert browser.execute_async_script('old.then(arguments[0])') == sse(ACTION)
            return after(parser,browser,el)
        monkeypatch.setattr(chat[3], 'after_submit', late)
    before = physical(client[1])
    reply = post('/chat', chat_id=cid, prompt='check')
    assert physical(client[1]) == before
    if mode == 'pair':
        assert driver.execute_script('return [sends,regens,votes]') == [1,0,1]
        assert reply.status_code == 200 and reply.json['pending_confirmation'], reply.json
        plan = reply.json['preview']
        assert [d['path'] for d in plan['diffs']] == ['res://part.gd']
        rejected = post('/chat/confirm',chat_id=cid,approved=False,plan_id=plan['plan_id'],digest=plan['digest'])
        assert rejected.status_code == 200 and session.pending is None and physical(client[1]) == before
        return
    assert driver.execute_script('return [sends,regens,votes]') == [1,0,0]
    assert session.pending is None and session.ticket is None and not (client[1]/'part.gd').exists()
    if mode == 'fresh':
        assert reply.status_code == 200 and reply.json['response'] == 'wire answer', reply.json
        assert session.gateway._selection()['url'] == HOME+'c/bound'
        return
    assert session.gateway._selection()['url'] == HOME
    assert reply.status_code == (409 if mode=='mismatch' else 503), reply.json
    assert reply.json['details'] == {'retry_prompt':True}
    assert post('/chat/live_input', chat_id=cid, seq=1, text='late').json['applied'] is False
    if mode in ('partial','cards','json','second','badline','badend','earlydone','unclosed','sseerror','badchoice'):
        assert 'поток' in reply.json['error'].lower()
    if mode in ('duplicate','two_ids'): assert 'неоднозначный' in reply.json['error'].lower()
