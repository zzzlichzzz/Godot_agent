"""A new navigation clears only the previous attempt's start-screen notice."""
import configparser
import json
import time

import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


@pytest.mark.needs_live
@pytest.mark.parametrize('action,completed,fails', [
    ('p._on_sites_tab_requested()', 'screen._sites_view.visible and not screen.is_loading()', False),
    ('p._on_chats_tab_requested()', 'screen._chats_view.visible and not screen.is_loading()', False),
    ('p._on_start_new_chat("qwen")', 'p._current_chat_id != "" and p.get_node("VBoxContainer").visible', False),
    ('p._on_start_load_chat("missing-retry-chat")', 'not link.is_inflight() and not screen.is_loading()', True),
], ids=['sites', 'chats', 'new-chat', 'missing-chat'])
def test_new_navigation_drops_stale_notice_but_keeps_current_failure(dock_http, monkeypatch, action, completed, fails):
    app, project, state, driver, run = dock_http
    config = configparser.ConfigParser()
    config.read(project / 'addons/godot_agent/plugin.cfg', encoding='utf-8')
    # The disposable dock has no bundled updater; keep unrelated startup IO cached.
    (state / 'godot_agent_update_check.json').write_text(json.dumps({
        'current_version': config['plugin']['version'].strip('"'),
        'checked_at': int(time.time()), 'has_update': False,
    }), encoding='utf-8')
    attempts = []

    def wait_driver(*args, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            raise RuntimeError('STALE_NAVIGATION_NOTICE')
        return driver

    monkeypatch.setattr(app.extensions['native_references'].state, 'wait_driver', wait_driver)
    run(('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 10000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._link and p._start_screen and not p._link.is_inflight()):
        get_tree().quit(2);return
    var screen = p._start_screen
    var link = p._link
    p._on_start_new_chat("qwen")
    if not await until(func(): return not link.is_inflight() and not screen.is_loading() and "STALE_NAVIGATION_NOTICE" in screen._status.text):
        print("INITIAL_FAILURE_NOT_VISIBLE: ", screen._status.text)
        get_tree().quit(3);return
    if not screen._status.visible or not screen._status_panel.visible:
        get_tree().quit(4);return
    ACTION
    if not screen.is_loading() or screen._status.text != "" or screen._status.visible or screen._status_panel.visible:
        print("STALE_NOTICE_ON_NEW_NAVIGATION: ", screen._status.text)
        get_tree().quit(5);return
    # Repainting this SAME loading operation must preserve its own status/error.
    for tone in ["status", "error"]:
        screen.set_status("CURRENT_RETRY_NOTICE", tone)
        screen.show_loading("Same operation")
        if screen._status.text != "CURRENT_RETRY_NOTICE" or not screen._status.visible or not screen._status_panel.visible:
            print("CURRENT_NOTICE_WAS_CLEARED")
            get_tree().quit(6);return
    if not await until(func(): return COMPLETED):
        print("RETRY_DID_NOT_FINISH: ", screen._status.text)
        get_tree().quit(7);return
    if FAILS and (screen._status.text in ["", "CURRENT_RETRY_NOTICE", "STALE_NAVIGATION_NOTICE"] or not screen._status.visible or not screen._status_panel.visible):
        print("CURRENT_FAILURE_NOT_VISIBLE: ", screen._status.text)
        get_tree().quit(8);return
    get_tree().quit(0)
''').replace('ACTION', action).replace('COMPLETED', completed).replace('FAILS', str(fails).lower()))
