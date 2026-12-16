extends SceneTree
## Opt-in debug launch only; no autoload or project setting is installed.

const NAMESPACE := "godot_agent_diagnostics"
const PROTOCOL := 1

var _sink: Logger = null
var _run_id := ""
var _sent_sequence := -1
var _next_send := 0


func _init() -> void:
	if OS.get_environment("GODOT_AGENT_MCP_DIAGNOSTICS") != "1" or not EngineDebugger.is_active():
		return
	var script := load(get_script().resource_path.get_base_dir().path_join("agent_diagnostic_logger.gd"))
	if script == null:
		return
	_sink = script.new()
	OS.add_logger(_sink)
	EngineDebugger.register_message_capture(NAMESPACE, _capture)
	process_frame.connect(_publish)
	EngineDebugger.send_message(NAMESPACE + ":ready", [{"protocol": PROTOCOL}])


func _capture(message: String, data: Array) -> bool:
	if message not in ["bind", "snapshot"]:
		return false
	if data.size() == 1 and data[0] is Dictionary and data[0].get("protocol") == PROTOCOL:
		var run: Variant = data[0].get("run_id")
		if message == "bind" and run is String and run.length() == 32 and _run_id.is_empty():
			_run_id = run
			_publish(true)
		elif message == "snapshot" and not _run_id.is_empty() and run == _run_id:
			_publish(true)
	return true


func _publish(force: bool = false) -> void:
	if _sink == null or _run_id.is_empty() or not EngineDebugger.is_active():
		return
	var now := Time.get_ticks_msec()
	if not force and now < _next_send:
		return
	_next_send = now + 200
	var data: Dictionary = _sink.call("snapshot", -1 if force else _sent_sequence)
	if data.is_empty():
		return
	_sent_sequence = data["sequence"]
	data["protocol"] = PROTOCOL
	data["run_id"] = _run_id
	EngineDebugger.send_message(NAMESPACE + ":snapshot", [data])


func _finalize() -> void:
	if _sink != null:
		OS.remove_logger(_sink)
		_publish(true)
		_sink = null
		if EngineDebugger.is_active():
			EngineDebugger.unregister_message_capture(NAMESPACE)
