"""Real Chrome composer, delayed provider notice, explicit retry, and a quoted notice."""
import pytest
from .test_studio_conversation import local_studio
from .test_qwen_dispatch import HOME, connect
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.panel_tf.test_control_envelope import panel_body
from tests.py.transfer_t1.test_write import client


PAGE = '''<textarea class="message-input-textarea"></textarea>
<div class="qwen-chat-message-assistant"><div class="error" id="original"></div></div>
<button role="button" aria-label="Regenerate" onclick="regens++">Regenerate</button>
<script>
const msg='Oops! There was an issue connecting to Qwen3.7-Plus.\\nInvalid input chat parent_id old-id is not exist.';
original.innerText=msg;
window.sends=0; window.regens=0;
document.querySelector('textarea').onkeydown=e=>{
 if(e.key!=='Enter')return; e.preventDefault();e.target.value=''; sends++;
 const turn=document.createElement('div'); turn.className='qwen-chat-message-assistant'; document.body.append(turn);
 const quote=document.createElement('div'); quote.className='response-message-content'; turn.append(quote);
 quote.innerHTML='<div class="qwen-markdown"><span role="alert"></span></div>'; quote.firstChild.firstChild.innerText=msg;
 if(sends===1)setTimeout(()=>{const err=document.createElement('div');err.className='response-error';err.innerText=msg;turn.append(err)},900);
 else {quote.firstChild.append('\\n===DONE===');turn.insertAdjacentHTML('beforeend','<div class="response-message-footer"><div class="qwen-chat-package-comp-new-action-control-icons"></div></div>');}
};</script>'''


@pytest.mark.needs_live
@pytest.mark.parametrize('local_studio,notice',[
    ({HOME+'*':PAGE},'parent'),
    ({HOME+'*':PAGE.replace(PAGE.split("const msg='")[1].split("';")[0],'Network error. Please try again.')},
        'Network error. Please try again.'),
],indirect=['local_studio'])
def test_failed_delivery_then_explicit_retry(local_studio, client, cold_tf6, monkeypatch,notice):
    http, headers, state, _, (_, _, app) = cold_tf6
    browser = local_studio
    connect(app, browser, monkeypatch)
    def post(path, **kw):
        body = dict(panel_body(app,state,**kw),allow_addons=False,allow_self_edit=False)
        return http.post(path, headers=headers, json=body)
    cid=post('/chats/new',site_id='qwen').json['current_id']
    r = post('/chat', chat_id=cid, prompt='one question')
    assert r.status_code!=200 and r.json.get('details')=={'retry_prompt':True}, r.json
    assert browser.execute_script('return [sends,regens]')==[1,0]
    r = post('/chat', chat_id=cid, prompt='one question')
    assert r.status_code==200 and ('is not exist' if notice=='parent' else notice) in r.json['response'],r.json
    assert browser.execute_script('return [sends,regens]')==[2,0]


@pytest.mark.needs_live
@pytest.mark.parametrize('local_studio',[{'https://chat.qwen.ai/*':'<textarea></textarea>'}],indirect=True)
def test_completion_fails_before_headers_on_its_own_tab(local_studio):
    from selenium.webdriver.support.ui import WebDriverWait
    from python.substrate.llm.browser.qwen_request_watch import QwenRequestWatch
    browser=local_studio; url='https://chat.qwen.ai/'; endpoint='/api/v2/chat/completions'
    tab=browser.current_window_handle; other=next(h for h in browser.window_handles if h!=tab)
    def fail(path):
        browser.execute_async_script("fetch(arguments[0],{method:'POST'}).catch(()=>{}).then(arguments[1]);",path)
    browser.get(url);fail(endpoint)
    watch=QwenRequestWatch.attach(browser); assert watch is not None
    try:
        browser.switch_to.window(other);browser.get(url);fail(endpoint)
        browser.switch_to.window(tab);fail('/assets/other');assert watch.failure is None
        fail(endpoint+'?chat_id=fixture')
        assert WebDriverWait(browser,3).until(lambda _:watch.failure).startswith('net::ERR_')
    finally: watch.cdp.close()
