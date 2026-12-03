"""Real dock choices; only the external helper launch is replaced by a recorder."""
import hashlib
import re

import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


def addon_identity(addon):
    result = {}
    for path in addon.rglob('*'):
        if not path.is_file() or path.suffix == '.uid':
            continue
        data = path.read_bytes()
        if path.relative_to(addon).as_posix() == 'editor/native/agent_server.gd':
            # dock_http rewrites this port via read_text/write_text (also EOLs).
            data = path.read_text('utf-8').encode('utf-8')
            data, changed = re.subn(rb'(?m)^(const HOST := "127\.0\.0\.1:)[0-9]+("\r?)$',
                rb'\g<1>5000\2', data)
            assert changed == 1, 'only the server bind port is fixture-specific'
        result[path.relative_to(addon)] = hashlib.sha256(data).hexdigest()
    return result


@pytest.mark.needs_live
def test_update_offer_is_optional_persistent_and_manual_check_still_works(dock_http):
    _, project, _, _, run = dock_http
    updater = project / 'addons/godot_agent/editor/native/agent_updater.gd'
    updater.rename(updater.with_name('production_updater.gd'))
    updater.write_text('''@tool
extends "production_updater.gd"
var launched: Array = []
func _launch(operation: String, _fresh: bool) -> void:
    launched.append(operation)
''', 'utf-8')
    addon = project / 'addons/godot_agent'
    before = addon_identity(addon)
    run('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 8000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._update_offer and p._link and not p._link.is_inflight()):
        get_tree().quit(2);return
    var offer = p._update_offer
    var updater = p._updater
    var launches: int = updater.launched.size()
    var info := {"has_update":true,"version":"0.10.1","body":"Synthetic test release"}
    p._on_server_state_changed(false)
    updater._publish(info)
    if offer.visible: get_tree().quit(3);return
    p._on_server_state_changed(true)
    if not offer.visible: get_tree().quit(4);return
    offer.get_cancel_button().pressed.emit()
    await get_tree().process_frame
    if offer.visible or updater.launched.size() != launches:
        get_tree().quit(5);return
    p._on_server_state_changed(true)
    updater._publish(info)
    if offer.visible: get_tree().quit(6);return
    info.version = "0.10.2"
    updater._publish(info)
    if not offer.visible: get_tree().quit(7);return
    offer.get_ok_button().pressed.emit()
    await get_tree().process_frame
    if not p._update_dialog.visible or updater.launched.size() != launches:
        get_tree().quit(17);return
    p._update_dialog.hide()
    info.version = "0.10.3"
    updater._publish(info)
    if not offer.visible: get_tree().quit(18);return
    offer._never.button_pressed = true
    offer.get_cancel_button().pressed.emit()
    await get_tree().process_frame
    var next = load(offer.get_script().resource_path).new()
    p.add_child(next)
    next.set_release(info)
    next.set_server_running(true)
    if next.automatic_enabled() or next.visible or updater.launched.size() != launches:
        get_tree().quit(8);return
    next.queue_free()
    info.version = "0.10.4"
    updater._publish(info)
    if offer.visible or not p._update_badge.visible:
        get_tree().quit(9);return
    p._on_settings_pressed()
    if p._update_auto_offer_check.button_pressed: get_tree().quit(10);return
    p._update_check_btn.pressed.emit()
    if updater.launched.back() != "check": get_tree().quit(11);return
    updater._publish(info)
    if not p._update_dialog.visible or offer.visible:
        get_tree().quit(12);return
    p._update_dialog_btn_auto.pressed.emit()
    if updater.launched.back() != "prepare" or "apply" in updater.launched:
        get_tree().quit(13);return
    updater._confirm_plan({"version":"0.10.4","digest":"test-only","plan":{"files":[]}})
    updater._confirmation.get_cancel_button().pressed.emit()
    await get_tree().process_frame
    if "apply" in updater.launched: get_tree().quit(14);return
    p._on_updater_error("synthetic offline check")
    var error_text: String = p._update_check_status_label.text
    p._on_updater_check_completed(false,{})
    if p._update_check_status_label.text != error_text: get_tree().quit(15);return
    p._update_auto_offer_check.button_pressed = true
    if not offer.automatic_enabled(): get_tree().quit(16);return
    get_tree().quit(0)
''')
    after = addon_identity(addon)
    assert after == before, 'Declining/preparing without approval must not modify the addon'
