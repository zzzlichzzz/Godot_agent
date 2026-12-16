@tool
extends EditorDebuggerPlugin
## Bounded local transport, deliberately separate from AgentRuntimeBridge.

const NAMESPACE := "godot_agent_diagnostics"
const PROTOCOL := 1
const MAX_PAYLOAD := 50 * 1024

var _sink: Logger = null
var _session_id := -1
var _run_id := ""
var _run_provenance_id := ""
var _runtime := {"items": [], "dropped": 0, "status": "not_running"}
var _launch_status := "awaiting_runtime"
var _expect_session := false
var _launch_time := 0
var _parse_reason := ""
var _parse_error := {}
var _managed: Array = []
var _managed_count := 0
var _since := Time.get_unix_time_from_system()


func start_logger() -> void:
	var script := load(get_script().resource_path.get_base_dir().path_join("agent_diagnostic_logger.gd"))
	if script != null:
		_sink = script.new()
		OS.add_logger(_sink)


func close() -> void:
	_expect_session = false
	_clear_run()
	if _sink != null:
		OS.remove_logger(_sink)
		_sink = null
	_runtime = {"items": [], "dropped": 0, "status": "not_running"}
	_session_id = -1
	_run_id = ""
	_run_provenance_id = ""


func launch_args(scene: String, args: PackedStringArray) -> PackedStringArray:
	_clear_run()
	_expect_session = false
	_launch_status = "awaiting_runtime"
	_runtime = {"items": [], "dropped": 0, "status": _launch_status}
	_run_id = ""
	_run_provenance_id = ""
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
	runtime["items"].append_array(_managed)
	runtime["dropped"] += _managed_count - _managed.size()
	if not _parse_error.is_empty():
		runtime["items"].append(_parse_error)
	while runtime["items"].size() > 32 or JSON.stringify(runtime).to_utf8_buffer().size() > MAX_PAYLOAD:
		if runtime["items"].is_empty(): break
		runtime["items"].pop_front()
		runtime["dropped"] += 1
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
	var result := {"status": "ok", "engine_version": Engine.get_version_info()["string"], "running": running,
		"editor": _sink.call("snapshot") if _sink != null else {}, "runtime": runtime}
	if ClassDB.class_exists("CSharpScript"):
		var profile := EditorInterface.get_editor_paths().get_data_dir().replace("\\", "/")
		result["dotnet"] = {"since": _since, "profile": profile.sha256_text(),
			"assembly": ProjectSettings.get_setting("dotnet/project/assembly_name", ""),
			"directory": ProjectSettings.get_setting("dotnet/project/solution_directory", "")}
	return result


func _has_capture(capture: String) -> bool:
	return capture == NAMESPACE


func _setup_session(session_id: int) -> void:
	var session := get_session(session_id)
	if session == null:
		return
	session.started.connect(_started.bind(session_id))
	session.stopped.connect(_stopped.bind(session_id))
	session.breaked.connect(_breaked.bind(session_id))
	_watch_metadata(session, session_id)
	if session.is_active():
		_started(session_id)


func _started(session_id: int) -> void:
	if not _expect_session:
		return
	_expect_session = false
	_clear_run()
	_session_id = session_id
	_run_id = Crypto.new().generate_random_bytes(16).hex_encode()
	_run_provenance_id = Crypto.new().generate_random_bytes(16).hex_encode()
	_runtime = {"items": [], "dropped": 0, "sequence": -1, "status": _launch_status,
		"run_id": _run_provenance_id}
	_bind(session_id)


func _clear_run() -> void:
	_managed.clear()
	_managed_count = 0
	_clear_parse()


func _clear_parse() -> void:
	_parse_reason = ""
	_parse_error = {}


func _watch_metadata(session: EditorDebuggerSession, session_id: int) -> void:
	# Godot 4.8 pauses before Logger sees parser errors. The public session
	# forwards only can_debug. Observe the same sender's metadata signals
	# if present; never scrape the editor UI or request variables/continuation.
	for connection in session.get_incoming_connections():
		var sig: Signal = connection["signal"]
		if sig.get_name() != &"breaked":
			continue
		var sender := sig.get_object()
		if sender == null:
			continue
		if sender.has_signal("stack_dump"):
			sig.connect(_on_reason.bind(session_id))
			sender.connect("stack_dump", _on_frames.bind(session_id))
		if ClassDB.class_exists("CSharpScript") and sender.has_signal("debug_data"):
			sender.connect("debug_data", _on_debug_data.bind(session_id))
		return


func _on_debug_data(msg: String, data: Array, session_id: int) -> void:
	# DebuggerMarshalls::OutputError. Managed exceptions bypass Logger; regular
	# GD.PushError/Warning have an empty description and already go through it.
	if msg != "error" or session_id != _session_id or _run_id.is_empty(): return
	if data.size() < 14 or data.size() > 203 or not data[10] is int \
			or data[10] != data.size() - 11 or data[10] % 3 != 0: return
	if not data[9] is bool or data[9] or not data[7] is String or not data[8] is String \
			or data[7].is_empty() or data[7].length() > 256 or not data[8].begins_with(data[7] + ":"): return
	if not data[4] is String or not data[4].ends_with(".cs") or not data[6] is int: return
	var frames: Array = []
	var root := ProjectSettings.globalize_path("res://").replace("\\", "/").trim_suffix("/") + "/"
	for i in range(11, data.size(), 3):
		if not data[i] is String or not data[i+1] is String or not data[i+2] is int: return
		var path: String = data[i].replace("\\", "/")
		if path.begins_with(root): path = "res://" + path.trim_prefix(root)
		if not path.begins_with("res://") or path.begins_with("res://.godot/mono/temp/obj/"): continue
		if path.length() > 1024: return
		frames.append({"file": path, "line": data[i+2], "function": data[i+1].left(96)})
		if frames.size() == 6: break
	if frames.is_empty() or frames[0].file != data[4]: return
	_managed_count += 1
	_managed.append({"sequence": 1000000000 + _managed_count, "type": 2, "file": data[4],
		"line": data[6], "message": data[8].left(2048), "stack": frames})
	if _managed.size() > 32: _managed.pop_front()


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
	if not payload.get("dropped", 0) is int: return true
	_runtime = {"items": payload["items"].duplicate(true), "dropped": payload.get("dropped", 0),
		"sequence": payload["sequence"], "status": "capturing", "run_id": _run_provenance_id}
	return true
