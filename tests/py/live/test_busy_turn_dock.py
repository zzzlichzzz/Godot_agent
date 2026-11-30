"""Regression probes for browser traffic originating in the real dock."""
from threading import Event

import pytest
from flask import request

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
