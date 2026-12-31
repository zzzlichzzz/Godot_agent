"""Dispatch actual keyboard events to the focused chat composer in the editor."""
import pytest
from flask import request

from .test_busy_turn_dock import DOCK
from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


@pytest.mark.needs_live
@pytest.mark.parametrize('mode', ['browser', 'api'])
def test_enter_sends_the_multiline_draft_once_in_both_chat_modes(dock_http,monkeypatch,mode):
    app,_,_,driver,run=dock_http
    prompts=[]
    @app.before_request
    def capture():
        if request.path=='/chat':prompts.append(request.json['prompt'])
    if mode=='browser':
        with app.extensions['native_references'].scope():
            from python.substrate.llm.browser.backends.browser_backend import BrowserBackend
        def send(*args,**kw):
            driver.current_url='https://chat.qwen.ai/c/keyboard';return {'text':'OK.'}
        monkeypatch.setattr(BrowserBackend,'send',send)
    else:
        from python.substrate.assistant.server import chat_routes
        from python.substrate.llm.backends.api_backend import ApiBackend
        monkeypatch.setattr(chat_routes.providers,'readiness',lambda _provider:(True,''))
        def send(_backend,prompt):
            return {'text':'OK.','raw':'OK.\n===DONE===','finish_reason':'stop'}
        monkeypatch.setattr(ApiBackend,'send',send)
    run(DOCK+'''    var host = p.get_parent()
    while host and not host is EditorDock: host = host.get_parent()
    if host: host.make_visible()
    else: Engine.get_meta("_godot_agent_entry_owner")._promote_dock_tab()
    if %s == "api": p._on_start_new_api_chat("openrouter", "synthetic-keyboard-model")
    else: p._request_chats("new", {"site_id":"qwen"})
    if not await until(func(): return p.input_field.is_visible_in_tree() and p._current_chat_id!=""):
        get_tree().quit(3);return
    var field: TextEdit = p.input_field
    field.grab_focus(); field.insert_text_at_caret("First")
    press(field, KEY_ENTER, true)
    if field.text != "First\\n" or p._is_network_busy: get_tree().quit(4);return
    field.insert_text_at_caret("Second")
    press(field, KEY_ENTER)
    if not await until(func(): return field.text.is_empty() and not p._is_network_busy): get_tree().quit(5);return
    field.grab_focus(); field.insert_text_at_caret("Third")
    press(field, KEY_ENTER, false, true)
    if field.text!="Third" or p._is_network_busy: get_tree().quit(6);return
    press(field, KEY_KP_ENTER)
    if not await until(func(): return field.text.is_empty() and not p._is_network_busy): get_tree().quit(7);return
    get_tree().quit()
func press(field, code, shift=false, echo=false):
    var event := InputEventKey.new()
    event.keycode=code; event.pressed=true; event.shift_pressed=shift; event.echo=echo
    field.get_viewport().push_input(event)
    event=event.duplicate(); event.echo=false; event.pressed=false
    field.get_viewport().push_input(event)
 ''' % repr(mode))
    assert prompts==['First\nSecond','Third']
