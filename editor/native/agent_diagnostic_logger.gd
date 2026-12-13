@tool
extends Logger
## Raw engine primitive. Public severity/path/redaction policy belongs to Python.
## Never log, format backtraces, read variables, or call editor APIs in callbacks.

const MAX_ITEMS := 32
const MAX_TEXT := 2048
const MAX_STACK := 6
const MAX_SNAPSHOT_BYTES := 48 * 1024

var _lock := Mutex.new()
var _items: Array = []
var _sequence := 0
var _dropped := 0


func _log_message(_message: String, _error: bool) -> void:
	pass


func _log_error(function: String, file: String, line: int, code: String, rationale: String,
		_editor_notify: bool, error_type: int, script_backtraces: Array[ScriptBacktrace]) -> void:
	var frames: Array = []
	for trace in script_backtraces:
		for index in range(mini(trace.get_frame_count(), MAX_STACK - frames.size())):
			frames.append({"file": trace.get_frame_file(index).left(MAX_TEXT),
				"line": trace.get_frame_line(index), "function": trace.get_frame_function(index).left(96)})
		if frames.size() >= MAX_STACK:
			break
	var message := rationale if not rationale.is_empty() else code
	_lock.lock()
	_sequence += 1
	_items.append({"sequence": _sequence, "type": error_type, "message": message.left(MAX_TEXT),
		"file": file.left(MAX_TEXT), "line": line, "function": function.left(96), "stack": frames})
	if _items.size() > MAX_ITEMS:
		_items.pop_front()
		_dropped += 1
	_lock.unlock()


func snapshot(previous_sequence: int = -1) -> Dictionary:
	_lock.lock()
	if previous_sequence == _sequence:
		_lock.unlock()
		return {}
	var result := {"items": _items.duplicate(true), "dropped": _dropped, "sequence": _sequence}
	_lock.unlock()
	# Leave room for the other source and the envelope in the 128 KiB mailbox.
	while JSON.stringify(result).to_utf8_buffer().size() > MAX_SNAPSHOT_BYTES and not result["items"].is_empty():
		result["items"].pop_front()
		result["dropped"] += 1
	return result
