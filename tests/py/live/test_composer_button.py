"""Real dock: one full-height composer action, safe stop/retry and keyboard send."""
import time

import pytest
from flask import jsonify, request

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


START = '''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 12000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.03).timeout
    return check.call()
func require(value: bool, message: String) -> bool:
    if not value:
        printerr("COMPOSER: " + message)
        get_tree().quit(2)
    return value
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not require(await until(func(): return p._link and p._start_screen and not p._link.is_inflight() and not p._is_network_busy), "dock ready"): return
    p._request_chats("new", {"site_id":"qwen"})
    if not require(await until(func(): return p._current_chat_id!="" and p.get_node("VBoxContainer").visible and not p._is_network_busy), "chat ready"): return
'''


@pytest.mark.needs_live
def test_composer_has_one_tall_action_at_narrow_and_wide_widths(dock_http):
    _, _, _, _, run = dock_http
    run(START + '''
    var composer: BoxContainer = p.input_field.get_parent()
    var original := composer.get_parent()
    var viewport := SubViewport.new()
    viewport.size = Vector2i(420, 240)
    add_child(viewport)
    var column := VBoxContainer.new()
    viewport.add_child(column)
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    composer.reparent(column)
    for width in [420, 250]:
        viewport.size.x = width
        for i in 10: await get_tree().process_frame
        if not require(composer.get_children().filter(func(c): return c is Button).size() == 1, "one action"): return
        if not require(p.send_button.size.y >= p._T().px(44), "action is a usable touch target"): return
        if not require(composer.vertical == (width == 250), "responsive layout"): return
        if not composer.vertical and not require(p.send_button.size.y >= p.input_field.size.y - 1, "full-height action beside input"): return
        if not require(p.send_button.get_global_rect().end.x <= width + 1, "action fits dock"): return
    composer.reparent(original)
    get_tree().quit()
''')


@pytest.mark.needs_live
def test_same_action_stops_retries_and_does_not_cancel_on_enter(dock_http, monkeypatch):
    app, _, state, _, run = dock_http
    from python.substrate.llm.browser.backends.browser_backend import BrowserBackend

    sends, stops = [], []

    def send(self, prompt, cancel_cb, **kwargs):
        sends.append(prompt)
        (state / 'composer-running').touch()
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if cancel_cb() and (state / 'composer-release').exists():
                return {'text': 'Stopped', 'action': None}
            time.sleep(.02)
        raise AssertionError('Dock failed to stop its own turn')

    monkeypatch.setattr(BrowserBackend, 'send', send)

    @app.before_request
    def fail_first_stop():
        if request.path == '/chat/stop':
            stops.append(request.json.get('turn_id'))
            if len(stops) == 1:
                (state / 'composer-failed-stop').touch()
                return jsonify(error='Synthetic temporary stop failure'), 503
            (state / 'composer-stopped').touch()

    run(START + '''
    var action: Button = p.send_button
    p.input_field.text = "one turn"
    action.pressed.emit()
    if not require(await until(func(): return FileAccess.file_exists("user://composer-running")), "turn dispatched"): return
    var composer := action.get_parent()
    if not require(composer.get_children().filter(func(c): return c is Button and c.visible).size() == 1, "busy has one action, not Send + Stop"): return
    if not require(action.text == p._t("stop_btn") and not action.disabled, "same action becomes Stop"): return
    var enter := InputEventKey.new()
    enter.pressed = true
    enter.keycode = KEY_ENTER
    p._on_input_field_gui_input(enter)
    await get_tree().create_timer(0.15).timeout
    if not require(not FileAccess.file_exists("user://composer-failed-stop"), "Enter cannot cancel busy turn"): return
    action.pressed.emit()
    if not require(action.disabled and action.text == p._t("stopping"), "stopping is immediate"): return
    if not require(await until(func(): return not action.disabled), "failed stop can be retried"): return
    if not require(action.text == p._t("stop_btn") and p._is_network_busy, "failure preserves busy Stop"): return
    p._on_server_state_changed(false)
    if not require(action.disabled, "server loss disables action"): return
    p._on_server_state_changed(true)
    if not require(not action.disabled and action.text == p._t("stop_btn"), "busy stop survives server recovery"): return
    action.pressed.emit()
    if not require(await until(func(): return FileAccess.file_exists("user://composer-stopped")), "retry delivered"): return
    p._on_server_state_changed(true)
    p._on_language_changed()
    if not require(action.disabled and action.text == p._t("stopping"), "accepted stop remains pending across health/locale updates"): return
    FileAccess.open("user://composer-release", FileAccess.WRITE).close()
    if not require(await until(func(): return not p._is_network_busy), "turn finishes"): return
    if not require(action == p.send_button and action.text == p._t("send") and action.disabled, "completion restores Send but chat needs reopen"): return
    p._needs_reopen = false
    p._on_server_state_changed(true)
    if not require(not action.disabled and p.input_field.editable, "idle recovered"): return
    p._history_only = true
    p._set_ui_busy(false)
    if not require(action.disabled, "history is read-only"): return
    p._history_only = false
    p._on_reinit_pressed()
    if not require(p._request.kind == "init", "non-chat request started"): return
    if not require(action.disabled and action.text == p._t("sending"), "non-chat work is not a cancellable chat"): return
    if not require(await until(func(): return not p._is_network_busy), "refresh completed"): return
    get_tree().quit()
''')
    assert len(sends) == 1 and len(stops) == 2 and stops[0] == stops[1]
