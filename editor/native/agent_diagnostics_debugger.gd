@tool
extends EditorDebuggerPlugin
## Bounded local transport, deliberately separate from AgentRuntimeBridge.

const NAMESPACE := "godot_agent_diagnostics"
const PROTOCOL := 1
const MAX_PAYLOAD := 50 * 1024

var _sink: Logger = null
var _session_id := -1
var _run_id := ""
var _runtime := {"items": [], "dropped": 0, "status": "not_running"}
var _launch_status := "awaiting_runtime"
var _expect_session := false
var _launch_time := 0
var _parse_reason := ""
var _parse_error := {}


func start_logger() -> void:
	var script := load(get_script().resource_path.get_base_dir().path_join("agent_diagnostic_logger.gd"))
	if script != null:
		_sink = script.new()
		OS.add_logger(_sink)


func close() -> void:
	_expect_session = false
	_clear_parse()
	if _sink != null:
		OS.remove_logger(_sink)
		_sink = null
	_runtime = {"items": [], "dropped": 0, "status": "not_running"}
	_session_id = -1
	_run_id = ""


func launch_args(scene: String, args: PackedStringArray) -> PackedStringArray:
	_clear_parse()
	_expect_session = false
	_launch_status = "awaiting_runtime"
	_runtime = {"items": [], "dropped": 0, "status": _launch_status}
	_run_id = ""
	_session_id = -1
	if str(ProjectSettings.get_setting("application/run/main_loop_type", "SceneTree")) != "SceneTree":
		_launch_status = "custom_main_loop"
		return args
	var boundary := args.find("--")
	var plus := args.find("++")
	if plus >= 0 and (boundary < 0 or plus < boundary):
		boundary = plus
	var system := args if boundary < 0 else args.slice(0, boundary)
	for argument in system:
		if argument in ["-s", "--script", "--main-loop", "--scene"] or argument.begins_with("--script=") \
				or argument.begins_with("--main-loop=") or argument.begins_with("--scene="):
			_launch_status = "custom_launch"
			return args
	if not scene.begins_with("res://"):
		_launch_status = "custom_launch"
		return args
	var wrapped := system.duplicate()
	wrapped.append_array(PackedStringArray(["--script", get_script().resource_path.get_base_dir().path_join(
		"agent_diagnostics_tree.gd"), "--scene", scene]))
	if boundary >= 0:
		wrapped.append_array(args.slice(boundary))
	_expect_session = true
	_launch_time = Time.get_ticks_msec()
	return wrapped


func snapshot(running: bool) -> Dictionary:
	var runtime := _runtime.duplicate(true)
	if not _parse_error.is_empty():
		runtime["items"].append(_parse_error)
	var session := get_session(_session_id) if _session_id >= 0 else null
	if running and session != null and session.is_active() and session.is_breaked():
		runtime["status"] = "paused"
	if running and runtime["status"] == "not_running":
		runtime["status"] = "debugger_unavailable"
	if running and runtime["status"] == "awaiting_runtime" and Time.get_ticks_msec() - _launch_time > 10000:
		runtime["status"] = "debugger_unavailable"
	if not running and runtime["status"] in ["capturing", "awaiting_runtime"]:
		runtime["status"] = "stopped"
	if running and _launch_status in ["custom_launch", "custom_main_loop"]:
		runtime["status"] = _launch_status
	return {"status": "ok", "engine_version": Engine.get_version_info()["string"], "running": running,
		"editor": _sink.call("snapshot") if _sink != null else {}, "runtime": runtime}


func _has_capture(capture: String) -> bool:
	return capture == NAMESPACE


func _setup_session(session_id: int) -> void:
	var session := get_session(session_id)
	if session == null:
		return
	session.started.connect(_started.bind(session_id))
	session.stopped.connect(_stopped.bind(session_id))
	session.breaked.connect(_breaked.bind(session_id))
	_watch_parser(session, session_id)
	if session.is_active():
		_started(session_id)


func _started(session_id: int) -> void:
	if not _expect_session:
		return
	_expect_session = false
	_clear_parse()
	_session_id = session_id
	_run_id = Crypto.new().generate_random_bytes(16).hex_encode()
	_runtime = {"items": [], "dropped": 0, "sequence": -1, "status": _launch_status}
	_bind(session_id)


func _clear_parse() -> void:
	_parse_reason = ""
	_parse_error = {}


func _watch_parser(session: EditorDebuggerSession, session_id: int) -> void:
	# Godot 4.8 pauses before Logger sees parser errors. The public session
	# forwards only can_debug. Observe the same sender's two metadata signals
	# if present; never scrape the editor UI or request variables/continuation.
	for connection in session.get_incoming_connections():
		var sig: Signal = connection["signal"]
		if sig.get_name() != &"breaked":
			continue
		var sender := sig.get_object()
		if sender == null or not sender.has_signal("stack_dump"):
			continue
		sig.connect(_on_reason.bind(session_id))
		sender.connect("stack_dump", _on_frames.bind(session_id))
		return


func _on_reason(paused: bool, _can_debug: bool, reason: String, _has_stack: bool, session_id: int) -> void:
	if session_id != _session_id:
		return
	_clear_parse()
	if paused and reason.begins_with("Parser Error: "):
		_parse_reason = reason.left(2048)


func _on_frames(frames: Array, session_id: int) -> void:
	if session_id != _session_id or _parse_reason.is_empty() or frames.size() != 1 or not frames[0] is Dictionary:
		return
	var frame: Dictionary = frames[0]
	_parse_error = {"sequence": maxi(0, _runtime.get("sequence", 0)) + 1, "type": 2,
		"message": _parse_reason, "file": str(frame.get("file", "")).left(2048), "line": frame.get("line", 0)}
	_parse_reason = ""


func _bind(session_id: int) -> void:
	var session := get_session(session_id)
	if session != null and session.is_active() and session_id == _session_id:
		session.send_message(NAMESPACE + ":bind", [{"protocol": PROTOCOL, "run_id": _run_id}])


func _stopped(session_id: int) -> void:
	if session_id == _session_id:
		_runtime["status"] = "stopped"
		_session_id = -1
		_run_id = ""


func _breaked(_can_debug: bool, session_id: int) -> void:
	# A frame callback cannot run while the game is paused. The debugger still
	# dispatches our namespace; request buffered errors without resuming execution.
	var session := get_session(session_id)
	if session_id == _session_id and session != null and session.is_active():
		session.send_message(NAMESPACE + ":snapshot", [{"protocol": PROTOCOL, "run_id": _run_id}])


func _capture(message: String, data: Array, session_id: int) -> bool:
	if not message in [NAMESPACE + ":ready", NAMESPACE + ":snapshot"]:
		return false
	if session_id != _session_id or _run_id.is_empty():
		return true
	var session := get_session(session_id)
	if session == null or not session.is_active() or data.size() != 1 \
			or not data[0] is Dictionary or data[0].get("protocol") != PROTOCOL:
		return true
	if message == NAMESPACE + ":ready":
		_bind(session_id)
		return true
	var payload: Dictionary = data[0]
	if payload.get("run_id") != _run_id or not payload.get("items") is Array \
			or payload["items"].size() > 32 or not payload.get("sequence") is int \
			or payload["sequence"] <= _runtime.get("sequence", -1) \
			or JSON.stringify(payload).to_utf8_buffer().size() > MAX_PAYLOAD:
		return true
	_runtime = {"items": payload["items"].duplicate(true), "dropped": payload.get("dropped", 0),
		"sequence": payload["sequence"], "status": "capturing"}
	return true
