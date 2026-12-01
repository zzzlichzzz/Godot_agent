"""Cold-start the browser menu in a real dock; only process launch and downtime are simulated."""
import pytest

from .test_qwen_dock_turn import dock_http
from .test_ui_bugs_live import isolated_native_project


@pytest.mark.needs_live
@pytest.mark.parametrize('page,kind', [('sites', 'sites'), ('chats', 'list')])
def test_browser_menu_waits_without_replacing_the_notice(dock_http, page, kind):
    _, project, _, _, run = dock_http
    link = project/'addons/godot_agent/editor/native/agent_navigation_link.gd'
    link.rename(link.with_name('production_navigation.gd'))
    link.write_text('''@tool
extends "production_navigation.gd"
var down := false
var launches := 0
var probes := 0
var fail_replay := false
func _launch_server_process() -> bool:
    launches += 1
    return true
func _fire(kind: String, extra: Dictionary, autostart: bool = true) -> void:
    var replay_failure := fail_replay and not _startup_probe and not autostart and kind in ["sites", "list"]
    if not down and not replay_failure:
        super._fire(kind, extra, autostart)
        return
    if replay_failure: fail_replay = false
    probes += 1
    _kind = kind
    _extra = extra
    _autostart_ok = autostart
    _inflight = true
    _on_response.call_deferred(HTTPRequest.RESULT_CANT_CONNECT, 0, PackedStringArray(), PackedByteArray())
''', 'utf-8')
    run(('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func until(check: Callable) -> bool:
    var end := Time.get_ticks_msec() + 8000
    while not check.call() and Time.get_ticks_msec() < end:
        await get_tree().create_timer(0.05).timeout
    return check.call()
func run():
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    if not await until(func(): return p._link and p._start_screen and not p._link.is_inflight()):
        get_tree().quit(2);return
    var start = p._start_screen
    var link = p._link
    link.down = true
    var errors := []
    link.link_status.connect(func(text, tone):
        if tone == "error": errors.append(text))
    # Startup refresh is still in flight when the user selects a page. Its late
    # failure must not cancel that newer navigation or publish a false error.
    link.request("BACKGROUND_KIND", {}, false)
    start.PAGE_tab_requested.emit()
    if not await until(func(): return link.launches == 1): get_tree().quit(3);return
    if not errors.is_empty() or p._pending_view != "PAGE":
        print("BACKGROUND_CANCELLED_NAVIGATION: ", errors, " pending=", p._pending_view)
        get_tree().quit(16);return
    var notice = start._status.text
    var heading = start._loading_label.text
    var changes := []
    link.link_status.connect(func(text, _kind):
        if text != notice: changes.append(text))
    # Stay unavailable longer than the former short connection window.
    if not await until(func(): return link.probes >= 14): get_tree().quit(4);return
    if not changes.is_empty() or not start.is_loading() or start._loading_label.text != heading:
        print("Cold-start status changed: ", changes);get_tree().quit(5);return
    start.loading_menu_requested.emit()
    await get_tree().create_timer(0.1).timeout
    start.PAGE_tab_requested.emit()
    if not await until(func(): return link._server_wait_left > 0): get_tree().quit(15);return
    # Re-enter while the SAME process is still starting, before any ready response.
    # The old anti-duplicate cooldown incorrectly cut 110 seconds down to ten.
    if link._server_wait_left < 180 or link.launches != 1:
        print("COLD_START_BUDGET_SHRANK: ", link._server_wait_left);get_tree().quit(14);return
    var hidden := []
    link.hide_loading_requested.connect(func(): hidden.append(p._pending_view))
    link.down = false
    if not await until(func(): return start._PAGE_view.visible and not start.is_loading()): get_tree().quit(6);return
    if "PAGE" in hidden or link.launches != 1 or not errors.is_empty(): get_tree().quit(7);return
    if not await until(func(): return not link.is_inflight() and link._queue.is_empty()): get_tree().quit(8);return
    start.PAGE_tab_requested.emit()
    if not await until(func(): return start._PAGE_view.visible and not start.is_loading()): get_tree().quit(17);return
    if link.launches != 1: get_tree().quit(18);return
    if not await until(func(): return not link.is_inflight() and link._queue.is_empty()): get_tree().quit(19);return
    # Readiness probes are silent; a failed foreground replay is NOT background.
    link.down = true
    start.PAGE_tab_requested.emit()
    if not await until(func(): return link._server_wait_left > 0): get_tree().quit(20);return
    link.fail_replay = true
    link.down = false
    if not await until(func(): return p._pending_view == "" and not start.is_loading() and start._status.text == p._t("srv_no_response")):
        print("FOREGROUND_REPLAY_FAILURE: pending=", p._pending_view, " status=", start._status.text)
        get_tree().quit(21);return
    if not await until(func(): return not link.is_inflight() and link._queue.is_empty()): get_tree().quit(22);return
    link.down = true
    start.chats_tab_requested.emit()
    if not await until(func(): return link._server_wait_left > 0): get_tree().quit(9);return
    start.loading_menu_requested.emit()
    await get_tree().create_timer(0.7).timeout
    if not start._home.visible or p._pending_view != "" or link._server_wait_left or not link._retry_after_server.is_empty():
        get_tree().quit(10);return
    start.sites_tab_requested.emit()
    if not await until(func(): return link._server_wait_left > 0): get_tree().quit(11);return
    link._server_wait_left = 1
    if not await until(func(): return not start.is_loading() and p._pending_view == ""): get_tree().quit(12);return
    if start._status.text != p._t("srv_fail") or link.launches != 1: get_tree().quit(13);return
    get_tree().quit(0)
''').replace('BACKGROUND_KIND', kind).replace('PAGE', page))
