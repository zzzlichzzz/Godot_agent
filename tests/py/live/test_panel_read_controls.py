"""Press real Godot read controls; record decisions instead of touching an HTTP listener."""
import subprocess

import pytest
from tests.py.live.test_ui_bugs_live import _find_godot, isolated_native_project


@pytest.mark.needs_live
def test_read_buttons_badge_pause_and_chat_reset(isolated_native_project):
    godot = _find_godot()
    if not godot:
        pytest.skip('Godot unavailable')
    project, env, _ = isolated_native_project
    (project / 'project.godot').write_text('config_version=5\n[application]\nconfig/name="read-ui-probe"\n', 'utf8')
    def run(*args):
        res = subprocess.run([godot, '--headless', '--path', str(project), *args], env=env,
                             capture_output=True, text=True, errors='replace', timeout=50)
        output = res.stdout + res.stderr
        assert res.returncode == 0 and 'SCRIPT ERROR' not in output, output
        return output
    run('--import')
    (project / 'probe.gd').write_text('''extends SceneTree
const Consent = preload("res://addons/godot_agent/editor/native/agent_read_consent.gd")
const RequestState = preload("res://addons/godot_agent/editor/native/agent_panel_request_state.gd")
class Transport:
    signal request_completed(result, code, headers, body)
    var calls := []
    func set_http_proxy(host, port): assert(host == "" and port == 0)
    func request(url, _headers, method, body):
        assert(url.ends_with("/chat/read/decision") and method == HTTPClient.METHOD_POST)
        calls.append(JSON.parse_string(body))
        return OK
var _view
var _current_chat_id := "chat-A"
var _is_network_busy := false
var _request := RequestState.new()
var _chat_navigation_generation := 0
var _link = null
var http_request := Transport.new()
func _set_ui_busy(flag): _is_network_busy = flag
func _on_request_completed(kind, new_chat, result, code, _body):
    assert(kind == "read_decision" and not new_chat and not _is_network_busy)
    Consent.finish(self, result == OK and code == 200)
func accept():
    assert(_request.cancellable and _is_network_busy)
    http_request.request_completed.emit(OK, 200, PackedStringArray(), PackedByteArray())
    assert(not _request.cancellable and not _is_network_busy)
func _policy_json(body): return JSON.stringify(body)
func _json_headers(): return []
func _init(): call_deferred("journey")
func offer(id, pause=false):
    Consent.offer(self, {"chat_id": _current_chat_id, "id": id, "pause": pause, "action": {"action":"read_file","path":"res://hero.gd"}})
func click(index):
    var card = _view._chat_container.get_child(-1)
    assert(card.find_child("ReadTarget", true, false).text == "res://hero.gd")
    var details = card.find_child("RequestedAction", true, false)
    var toggle = card.find_child("ReadParameters", true, false)
    assert(not details.visible)
    var calls_before = http_request.calls.size()
    toggle.button_pressed = true
    assert(details.visible and JSON.parse_string(details.text).path == "res://hero.gd")
    assert(http_request.calls.size() == calls_before)
    card.find_child("Choices", true, false).get_child(index).pressed.emit()
    accept()
func journey():
    _view = load("res://addons/godot_agent/editor/native/agent_chat_view.gd").new()
    root.add_child(_view)
    _view._root_vbox = VBoxContainer.new()
    _view.add_child(_view._root_vbox)
    _view._chat_container = VBoxContainer.new()
    _view._root_vbox.add_child(_view._chat_container)
    offer("deny")
    assert(http_request.calls.is_empty())
    click(2)
    assert(not http_request.calls.back().approved)
    offer("once")
    click(0)
    offer("always")
    assert(http_request.calls.size() == 2 and http_request.calls.back().approved)
    click(1)
    assert(_view.is_auto_approve() and _view._auto_bar != null)
    offer("auto")
    var turn: String = _request._active.turn
    assert(turn.length() == 32 and http_request.calls.back() == {"chat_id":"chat-A","request_id":"auto","approved":true,"turn_id":turn})
    accept()
    offer("eighth", true)
    assert(http_request.calls.size() == 4)
    click(0)
    _view._auto_bar.find_child("AutoApproveOffButton", true, false).pressed.emit()
    offer("ask_again")
    assert(http_request.calls.size() == 5)
    click(1)
    _view.clear()
    _current_chat_id = "chat-B"
    offer("switched")
    assert(http_request.calls.size() == 6 and not _view.is_auto_approve())
    Consent.offer(self, {"chat_id":"chat-B", "id":"card", "action":{"action":"inspect_function","name":"hit","path":"res://hero.gd"}})
    var card = _view._chat_container.get_child(-1)
    assert(card.find_child("ReadTarget", true, false).text == "hit · res://hero.gd" and http_request.calls.size() == 6)
    card.find_child("Choices", true, false).get_child(1).pressed.emit()
    _chat_navigation_generation += 1
    accept()
    assert(not _view.is_auto_approve() and _view.get_meta("requested_grant") == "")
    print("READ_CONTROLS_OK")
    quit()
''', 'utf8')
    assert 'READ_CONTROLS_OK' in run('--script', 'res://probe.gd', '--quit-after', '240')
