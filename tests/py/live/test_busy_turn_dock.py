"""Regression probes for browser traffic originating in the real dock."""
import os
from pathlib import Path
from threading import Event

import pytest
from flask import jsonify, request

from .test_qwen_dock_turn import PROBE, dock_http
from .test_ui_bugs_live import isolated_native_project


DOCK = PROBE.split('    p._request_chats("new"')[0]


@pytest.mark.needs_live
def test_startup_cache_check_does_not_race_chat_creation(dock_http):
    app, _, _, _, run = dock_http
    checked = Event()

    @app.before_request
    def hold_cache_check():
        if request.path == '/project/api_cache_status':
            checked.set()
            Event().wait(0.5)

    run(DOCK+'''    p._request_chats("new", {"site_id":"deepseek"})
    if not await until(func(): return p._current_chat_id!="" and p.get_node("VBoxContainer").visible):
        get_tree().quit(3);return
    get_tree().quit()
''')
    assert checked.is_set()


@pytest.mark.needs_live
def test_manual_login_is_quiet_until_send(dock_http, monkeypatch):
    app, _, _, driver, run = dock_http
    refs = app.extensions['native_references']
    with refs.scope():
        from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    home = 'https://chat.deepseek.com/'
    refs.routes.selected_page.deepseek_verified_session = (driver, driver.current_window_handle)
    monkeypatch.setattr(refs.routes, '_navigate', lambda d, _: setattr(d, 'current_url', home+'sign_in') or True)
    events, inspections = [], []
    driver.execute_script = lambda *args: inspections.append(driver.current_url) or True

    @app.before_request
    def observe():
        events.append(request.path)
        if request.path == '/chat':
            assert driver.current_url == home+'sign_in' and inspections == []
            driver.current_url = home  # Person finished logging in, in this same window.

    def send(self, prompt, **kw):
        assert prompt.endswith('Login complete')
        driver.current_url = home+'a/chat/s/manual-probe'
        return {'text':'Received.'}

    monkeypatch.setattr(BrowserBackend, 'send', send)
    run(DOCK+'''    p._request_chats("new", {"site_id":"deepseek"})
    if not await until(func(): return p._current_chat_id!="" and p.get_node("VBoxContainer").visible):
        get_tree().quit(3);return
    p.input_field.text = "Login complete"
    await get_tree().create_timer(2.2).timeout
    p.send_button.pressed.emit()
    if not await until(func(): return not p._manual_sign_in and not p._is_network_busy and p.input_field.text==""):
        get_tree().quit(4);return
    get_tree().quit()
''')
    quiet = events[events.index('/chats/new')+1:events.index('/chat')]
    assert not {'/browser/page_status', '/chat/live_input'}.intersection(quiet)


@pytest.mark.needs_live
def test_open_deepseek_chat_mirrors_draft_without_sending(dock_http, tmp_path, monkeypatch):
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service

    chrome = os.environ.get('GODOT_AGENT_CHROME_PATH')
    driver_path = os.environ.get('GODOT_AGENT_CHROMEDRIVER_PATH')
    if not all(path and Path(path).is_file() for path in (chrome, driver_path)):
        pytest.skip('Set local Chrome and ChromeDriver paths; no driver downloads')

    options = webdriver.ChromeOptions()
    options.binary_location = chrome
    for flag in ('--headless=new', '--disable-background-networking', '--no-first-run',
                 '--disable-sync', '--disable-extensions', '--proxy-server=127.0.0.1:1',
                 f'--user-data-dir={tmp_path}/profile'):
        options.add_argument(flag)

    app, _, state, _, run = dock_http
    mirrored = []
    submitted = []
    created = []
    chat_url = 'https://chat.deepseek.com/a/chat/s/saved-probe'
    refs = app.extensions['native_references']

    class LocalDeepSeekRoute:
        def __init__(self, real_driver):
            self.real_driver = real_driver
            self.current_url = 'https://chat.deepseek.com/'

        def __getattr__(self, name):
            return getattr(self.real_driver, name)

    with webdriver.Chrome(service=Service(driver_path), options=options) as real_driver:
        real_driver.get('about:blank')
        real_driver.execute_script('''
            document.body.innerHTML='<form id="compose"><textarea id="chat-input"></textarea>'+
                '<button type="submit">Send</button></form>';
            window.sent=0;
            document.querySelector('#compose').addEventListener('submit',e=>{e.preventDefault();window.sent++});
        ''')
        route_driver = LocalDeepSeekRoute(real_driver)
        monkeypatch.setattr(refs.state, 'wait_driver', lambda *a, **kw: route_driver)
        monkeypatch.setattr(app.extensions['godot_session'].gateway, 'current_driver', lambda: route_driver)
        monkeypatch.setattr(refs.routes, '_navigate',
            lambda driver, url: setattr(driver, 'current_url', url) or True)

        @app.after_request
        def expose_saved_conversation(response):
            if request.path == '/chats/new' and response.status_code == 200:
                created.append(response.get_json()['current_id'])
                if len(created) == 1:
                    refs.routes.chat_store.update_chat(str(state), created[-1], url=chat_url)
                    route_driver.current_url = chat_url
                else:
                    route_driver.current_url = 'https://chat.deepseek.com/'
            return response

        @app.before_request
        def observe_live_input():
            if request.path == '/chat':
                submitted.append(request.json)
            if request.path == '/chat/live_input':
                mirrored.append({key: request.json.get(key) for key in ('chat_id', 'text', 'seq')})

        run(DOCK+'''    p._request_chats("new", {"site_id":"deepseek"})
    if not await until(func(): return p._current_chat_id!="" and p.get_node("VBoxContainer").visible and not p._link.is_inflight()):
        get_tree().quit(3);return
    var cid: String = p._current_chat_id
    p._request_chats("open", {"id":cid})
    if not await until(func(): return not p._link.is_inflight() and p.get_node("VBoxContainer").visible and not p._history_only):
        get_tree().quit(4);return
    if p._manual_sign_in:
        push_error("A saved DeepSeek conversation must allow draft mirroring")
        get_tree().quit(5);return
    p.input_field.insert_text_at_caret("draft in opened DeepSeek chat")
    if not await until(func(): return p._live_last_sent=="draft in opened DeepSeek chat" and not p._live_inflight):
        push_error("An opened, verified DeepSeek chat must mirror its draft without Send")
        get_tree().quit(6);return
    p._on_chat_new_pressed()
    if not await until(func(): return not p._link.is_inflight() and p._start_screen.visible):
        push_error("The plus button must open the site picker")
        get_tree().quit(7);return
    p._start_screen._pick_site("deepseek")
    if not await until(func(): return p._current_chat_id!="" and p._current_chat_id!=cid and not p._link.is_inflight()):
        push_error("Selecting DeepSeek from the plus flow must create a chat")
        get_tree().quit(8);return
    if p._manual_sign_in:
        push_error("A new DeepSeek home chat in the same authenticated window must allow draft mirroring")
        get_tree().quit(9);return
    p.input_field.insert_text_at_caret("draft in new DeepSeek chat")
    if not await until(func(): return p._live_last_sent=="draft in new DeepSeek chat" and not p._live_inflight):
        push_error("A new DeepSeek chat selected from plus must mirror its draft without Send")
        get_tree().quit(10);return
    get_tree().quit()
    ''')
        assert real_driver.execute_script('return [document.querySelector("#chat-input").value,window.sent]') == [
            'draft in new DeepSeek chat', 0]

    assert len(created) == 2
    assert mirrored and mirrored[-1]['text'] == 'draft in new DeepSeek chat'
    assert mirrored[-1]['chat_id'] and mirrored[-1]['seq'] > 0
    assert not submitted


@pytest.mark.needs_live
def test_timed_out_titles_do_not_interrupt_a_long_answer(dock_http, monkeypatch):
    app, _, state, driver, run = dock_http
    with app.extensions['native_references'].scope():
        from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
    first = Event(); streamed = Event(); timeout_seen = Event()
    answer = '0123456789 '*6000+'END OF ANSWER'

    # Stall the HTTP response after Flask releases the request's native scope.
    # The next turn must be able to enter that scope while the dock waits.
    serve = app.wsgi_app
    def delay_titles(environ, start_response):
        response = serve(environ, start_response)
        if environ['PATH_INFO'] == '/chats/list' and first.is_set() and not timeout_seen.is_set():
            (state/'titles-waiting').touch()
            assert timeout_seen.wait(12)
        return response
    monkeypatch.setattr(app, 'wsgi_app', delay_titles)

    @app.after_request
    def observe(response):
        if request.path=='/chat/progress' and response.json.get('chars')==len(answer): streamed.set()
        return response

    def send(self, prompt, progress_cb, **kw):
        if not first.is_set():
            first.set(); driver.current_url='https://chat.qwen.ai/c/long-turn'
            return {'text':'First answer.'}
        progress_cb(dict(phase='Writing', elapsed=1, chars=len(answer), stream=answer))
        assert streamed.wait(12)
        timeout_seen.set()
        return {'text':answer}

    monkeypatch.setattr(BrowserBackend, 'send', send)
    run(DOCK+'''    p._request_chats("new", {"site_id":"qwen"})
    if not await until(func(): return p._current_chat_id!="" and not p._link.is_inflight()):
        get_tree().quit(3);return
    var errors := []; var timeouts := []
    p._link._http.request_completed.connect(func(result, _code, _headers, _body):
        if result == HTTPRequest.RESULT_TIMEOUT: timeouts.append(result))
    p._link.link_status.connect(func(text, kind):
        if kind == "error": errors.append(text))
    p._link._http.timeout = 0.5
    p.input_field.text = "First"; p.send_button.pressed.emit()
    if not await until(func(): return FileAccess.file_exists("user://titles-waiting")):
        get_tree().quit(4);return
    p.input_field.text = "Long reply"; p.send_button.pressed.emit()
    var cards = p._view._chat_container
    var expected := "0123456789 ".repeat(6000) + "END OF ANSWER"
    if not await until(func(): return cards.get_children().any(func(c): return c is AgentMessageCard and c._full_text == expected)):
        get_tree().quit(5);return
    if timeouts.is_empty() or not errors.is_empty() or not p.get_node("VBoxContainer").visible or p._is_network_busy:
        get_tree().quit(6);return
    get_tree().quit()
''')
    assert streamed.is_set() and timeout_seen.is_set()
