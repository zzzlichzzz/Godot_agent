"""Real Linux dock: cancel, install once, then resume the selected browser chat."""
import sys

import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


@pytest.mark.needs_live
def test_browser_setup_from_failed_navigation(dock_http, monkeypatch):
    if sys.platform != 'linux': pytest.skip('Linux dock integration')
    app, project, state, driver, run = dock_http
    refs = app.extensions['native_references']
    # Use the actual request-local error handoff; replace only machine IO.
    from python.channels.http import native_fields
    from python.substrate.llm.browser import linux_packages
    monkeypatch.setattr(linux_packages, 'offer', lambda: 'mint22')
    marker = state/'installed-once'
    def wait():
        if marker.exists(): return driver
        raise linux_packages.DependencyError('No Chromium')
    monkeypatch.setattr(refs.state, 'wait_driver', native_fields.desktop_browser_wait(wait))
    primitive = project/'addons/godot_agent/editor/native/linux_setup_process.gd'
    primitive.write_text('''@tool
extends RefCounted
static func start(plan: String) -> int:
    if plan != "mint22" or FileAccess.file_exists("user://installed-once"): return -1
    FileAccess.open("user://installed-once", FileAccess.WRITE).store_string("installed")
    return OS.create_process("/usr/bin/true", [])
''', 'utf-8')
    run('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 10000
    while not check.call() and Time.get_ticks_msec() < end: await get_tree().create_timer(.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._link and p._start_screen and not p._link.is_inflight()): get_tree().quit(2);return
    p._on_start_new_chat("qwen")
    if not await until(func(): return p.has_node("BrowserPackageSetup") and p.get_node("BrowserPackageSetup").visible): get_tree().quit(3);return
    var dialog = p.get_node("BrowserPackageSetup")
    if not "chromium" in dialog.dialog_text or FileAccess.file_exists("user://installed-once"): get_tree().quit(4);return
    dialog.get_cancel_button().pressed.emit()
    if not await until(func(): return not dialog.visible) or FileAccess.file_exists("user://installed-once") or p._current_chat_id != "": get_tree().quit(5);return
    p._on_start_new_chat("qwen")
    if not await until(func(): return dialog.visible): get_tree().quit(6);return
    dialog.get_ok_button().pressed.emit()
    if not await until(func(): return p._current_chat_id != "" and p.get_node("VBoxContainer").visible): get_tree().quit(7);return
    if dialog.visible or not FileAccess.file_exists("user://installed-once"): get_tree().quit(8);return
    get_tree().quit()
''')
