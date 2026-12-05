"""Exercise the real native continuation transport on a disposable Godot project."""
import subprocess

import pytest

from tests.py.live.test_ui_bugs_live import _find_godot, isolated_native_project


@pytest.mark.needs_live
def test_native_continuation_binding_turn_id_and_transport_failure(isolated_native_project):
    godot = _find_godot()
    assert godot, 'Godot is required for the continuation UI boundary'
    project, env, _ = isolated_native_project
    (project/'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="continuation-ui-probe"\n', 'utf-8')

    def run(*args):
        result = subprocess.run([godot, '--headless', '--path', str(project), *args], env=env,
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        output = result.stdout + result.stderr
        assert result.returncode == 0 and 'SCRIPT ERROR' not in output, output
        return output

    run('--import')
    (project/'probe.gd').write_text('''extends SceneTree
const PanelActions = preload("res://addons/godot_agent/editor/native/agent_panel_part2.gd")
class Transport:
    var calls := []
    var result := OK
    func request(url, _headers, method, body):
        assert(url.ends_with("/chat/continue") and method == HTTPClient.METHOD_POST)
        calls.append(JSON.parse_string(body))
        return result
class View:
    var warnings := []
    var messages := []
    var cleared := false
    func add_system(text): messages.append(text)
    func add_warning(text): warnings.append(text)
    func clear_pending_system(): cleared = true
var _current_chat_id := "chat-A"
var _active_chat_turn := ""
var _pending_request_kind := ""
var _is_network_busy := false
var _new_after_turn := false
var _link = null
var _view := View.new()
var http_request := Transport.new()
var errors := []
func _set_ui_busy(value): _is_network_busy = value
func _policy_json(body): return JSON.stringify(body)
func _json_headers(): return []
func _t(key): return "%s " if key == "srv_error" else key
func _log_error(text): errors.append(text)
func _init(): call_deferred("journey")
func journey():
    var ticket := {"id":"once", "chat_id":"chat-A", "entry_id":"committed#1"}
    PanelActions._request_continuation(self, {"chat_id":"chat-B"})
    assert(http_request.calls.is_empty() and not _is_network_busy)
    PanelActions._request_continuation(self, ticket)
    assert(_is_network_busy and _pending_request_kind == "continuation")
    assert(_active_chat_turn.length() == 32 and _active_chat_turn.is_valid_hex_number())
    assert(http_request.calls.back() == {"id":"once", "chat_id":"chat-A",
        "entry_id":"committed#1", "turn_id":_active_chat_turn})
    assert(not ticket.has("turn_id"))
    var first_turn := _active_chat_turn
    http_request.result = ERR_CANT_CONNECT
    PanelActions._request_continuation(self, ticket)
    assert(http_request.calls.back().turn_id != first_turn)
    assert(not _is_network_busy and _active_chat_turn == "")
    assert(_view.warnings.back().contains("исходное изменение сохранено"))
    http_request.result = OK
    PanelActions._request_continuation(self, ticket)
    PanelActions._on_request_completed(self, OK, 409, PackedStringArray(),
        JSON.stringify({"error":"stale ticket"}).to_utf8_buffer())
    assert(not _is_network_busy and _active_chat_turn == "" and _view.cleared)
    assert(_view.warnings.back().contains("следующий шаг не применён"))
    assert(errors.size() == 1 and http_request.calls.size() == 3)
    print("TASK_CONTINUATION_UI_OK")
    quit()
''', 'utf-8')
    assert 'TASK_CONTINUATION_UI_OK' in run('--script', 'res://probe.gd', '--quit-after', '240')
