"""assistant.write live checks for extracted rollback and response scan behavior."""
import subprocess

import pytest

from tests.py.live.test_ui_bugs_live import _find_godot, import_native_project, isolated_native_project


@pytest.mark.needs_live
def test_rollback_handler_preview_apply_and_force_paths(isolated_native_project):
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot unavailable')
    project, env, _ = isolated_native_project
    import_native_project(project, env, godot)
    probe = r'''extends SceneTree
const Part2 = preload("res://addons/godot_agent/editor/native/agent_panel_part2.gd")
const Rollback = preload("res://addons/godot_agent/editor/native/agent_panel_rollback.gd")
const RequestState = preload("res://addons/godot_agent/editor/native/agent_panel_request_state.gd")
class Transport:
    signal request_completed(result, code, headers, body)
    func set_http_proxy(host, port): assert(host == "" and port == 0)
    func request(_url, _headers, _method, _body): return OK
class ProbeView:
    extends Node
    var events: Array = []
    func add_warning(text): events.append(["warning", str(text)])
    func add_system(text): events.append(["system", str(text)])
    func add_success(text): events.append(["success", str(text)])
    func scroll_to_end(force=false): events.append(["scroll", force])
class ProbePanel:
    extends Node
    var _view
    var _link = null
    var _request := RequestState.new()
    var http_request := Transport.new()
    var _current_chat_id := "original"
    var _chat_navigation_generation := 0
    var completed := []
    var _rollback_entry_id = ""
    var _rollback_force_next = false
    var _rollback_force_entry_id = ""
    var _plan_rollback_force_next = false
    var _plan_rollback_chain_id = "chain-1"
    var _is_network_busy = false
    var dialogs: Array = []
    var plan_dialogs: Array = []
    var synced: Array = []
    var reloaded: Array = []
    var closed: Array = []
    var errors: Array = []
    var _plan_active := true
    var reloads := 0
    var scrolls := 0
    var _hl = null
    func _init():
        _view = ProbeView.new()
        add_child(_view)
    func _t(key):
        if key == "plan_rb_step_desc": return "%s / %s"
        if key == "srv_error": return "HTTP %s "
        if key == "error_prefix": return "ERROR "
        return str(key)
    func _set_ui_busy(busy): _is_network_busy = busy
    func _json_headers(): return []
    func _policy_json(body): return JSON.stringify(body)
    func _on_request_completed(kind, new_chat, result, code, body):
        completed.append(kind)
        if kind == "rollback": await Part2._on_request_completed(self, kind, new_chat, result, code, body)
    func _show_rollback_dialog(desc): dialogs.append(str(desc))
    func _show_plan_rollback_dialog(chain, desc): plan_dialogs.append([str(chain), str(desc)])
    func _note_autoload_removed(_json): pass
    func _maybe_prompt_project_reload(_json): pass
    func _sync_open_script_with_disk(path): synced.append(str(path))
    func _auto_reload_changed_scene(path): reloaded.append(str(path))
    func _close_ghost_script_tab(path): closed.append(str(path))
    func _force_reload_open_script(): reloads += 1
    func _end_plan_execution(): _plan_active = false
    func _scroll_chat_to_end(): scrolls += 1
    func _log_error(text): errors.append(str(text))
func _init(): call_deferred("journey")
func journey():
    assert(not Part2._response_requires_project_scan('rollback_preview'))
    assert(not Part2._response_requires_project_scan('api_cache_status'))
    assert(not Part2._response_requires_project_scan('chat'))
    assert(Part2._response_requires_project_scan('rollback'))
    assert(Part2._response_requires_project_scan('confirm'))
    var panel = ProbePanel.new()
    root.add_child(panel)
    assert(panel._request.send(panel, "request_state_probe", "probe", {}) == OK)
    assert(panel._is_network_busy and panel._request.kind == "request_state_probe")
    assert(panel._request.send(panel, "overlap", "probe", {}) == ERR_BUSY)
    panel.http_request.request_completed.emit(OK, 200, PackedStringArray(), PackedByteArray())
    assert(panel.completed == ["request_state_probe"] and not panel._is_network_busy and panel._request.kind == "")
    panel._rollback_entry_id = "plan#1"
    await Rollback.handle_success(panel, "rollback_preview", {"found":true,"blocked":true,"description":"state changed"})
    assert(panel.dialogs.is_empty() and panel._rollback_entry_id == "")
    assert(panel._view.events[0] == ["warning", "state changed"])

    panel._rollback_entry_id = "plan#2"
    await Rollback.handle_success(panel, "rollback_preview", {"found":true,"blocked":false,"description":"undo this","chain_id":"chain-1","chain_total":3})
    assert(panel.dialogs == ["undo this"] and panel.plan_dialogs.is_empty())
    panel._rollback_entry_id = ""
    await Rollback.handle_success(panel, "rollback_preview", {"found":true,"blocked":false,"description":"undo chain","chain_id":"chain-1","chain_total":3})
    assert(panel.plan_dialogs.size() == 1 and panel.plan_dialogs[0][0] == "chain-1")
    panel._rollback_entry_id = "missing#1"
    await Rollback.handle_success(panel, "rollback_preview", {"found":false,"gone":true})
    assert(panel._rollback_entry_id == "" and panel._view.events.back() == ["scroll", true])

    var keep = FileAccess.open("res://keep.gd", FileAccess.WRITE)
    keep.store_string("extends Node\n")
    keep.close()
    await Rollback.handle_success(panel, "rollback", {"message":"restored","paths":["res://keep.gd","res://removed.gd"]})
    assert(panel.synced == ["res://keep.gd"] and panel.reloaded == ["res://keep.gd"])
    assert(panel.closed == ["res://removed.gd"] and panel.scrolls == 1)

    var plans = preload("res://addons/godot_agent/editor/native/agent_panel_plan_replies.gd")
    var count = panel._view.events.size()
    await plans.step(panel, {"ok":true,"index":0,"changed_path":"res://world.tscn"}, false)
    assert(not panel._plan_active and panel.reloads == 1 and panel.reloaded.back() == "res://world.tscn")
    await Rollback.handle_success(panel, "plan_rollback_chain", {"paths":["res://keep.gd","res://gone.gd"]}, false)
    assert(panel.synced == ["res://keep.gd", "res://keep.gd"] and panel.closed.back() == "res://gone.gd")
    assert(panel._view.events.size() == count and panel.scrolls == 1)

    panel._rollback_entry_id = "plan#2"
    var body = JSON.stringify({"needs_force":true,"error":"conflict"}).to_utf8_buffer()
    Part2._send_rollback_request(panel, false)
    panel.http_request.request_completed.emit(OK, 409, PackedStringArray(), body)
    await process_frame
    assert(panel.completed.back() == "rollback" and not panel._is_network_busy)
    assert(panel._rollback_force_next and panel._rollback_force_entry_id == "plan#2")
    assert(not panel.errors.is_empty() and panel.errors.back() == "HTTP 409 conflict")
    print("PANEL_ROLLBACK_HANDLER_OK")
    quit()
'''
    (project / 'probe.gd').write_text(probe, encoding='utf-8')
    run_env = dict(env, GODOT_BIN=godot)
    result = subprocess.run(
        [godot, '--headless', '--path', str(project), '--script', 'res://probe.gd', '--quit-after', '240'],
        env=run_env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90,
    )
    output = (result.stdout or '') + '\n' + (result.stderr or '')
    assert result.returncode == 0 and 'PANEL_ROLLBACK_HANDLER_OK' in output, output
    assert 'SCRIPT ERROR' not in output, output
