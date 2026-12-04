@tool
extends Node
## The editor thread owns the worker and records its result; only the blocking
## operating-system process creation runs on this thread.

signal completed(result: Dictionary)

var _thread: Thread
var _busy := false


func is_busy() -> bool:
	return _busy


func start(candidates: Array, editor_binary: String) -> bool:
	if _busy:
		return true
	_busy = true
	_thread = Thread.new()
	var error := _thread.start(_run.bind(candidates.duplicate(true), editor_binary))
	if error != OK:
		_thread = null
		_busy = false
		return false
	set_process(true)
	return true


func _run(candidates: Array, editor_binary: String) -> Dictionary:
	var failures: Array = []
	for candidate in candidates:
		var executable := str(candidate.get("executable", ""))
		if executable.is_empty():
			continue
		var args: PackedStringArray = candidate.get("args", PackedStringArray()).duplicate()
		args.append("--godot-bin")
		args.append(editor_binary)
		var started := Time.get_ticks_usec()
		var pid := OS.create_process(executable, args, true)
		var elapsed := int((Time.get_ticks_usec() - started) / 1000)
		if pid > 0:
			return {"pid": pid, "path": executable, "source": str(candidate.get("source", "")),
				"cached": bool(candidate.get("cached", false)), "elapsed_ms": elapsed}
		failures.append({"path": executable, "source": str(candidate.get("source", "")), "elapsed_ms": elapsed})
	return {"pid": 0, "failures": failures}


func _process(_delta: float) -> void:
	if _thread == null or _thread.is_alive():
		return
	var result: Dictionary = _thread.wait_to_finish()
	_thread = null
	_busy = false
	_record_process(result)
	completed.emit(result)
	queue_free()


func _record_process(result: Dictionary) -> void:
	var pid := int(result.get("pid", 0))
	if pid <= 0:
		return
	AgentServer.save_server_pid(pid)
	if bool(result.get("cached", false)):
		var path := str(result.get("path", ""))
		var file := FileAccess.open("user://godot_agent_server_path.txt", FileAccess.WRITE)
		if file != null:
			file.store_string(path)
			file.close()


func _exit_tree() -> void:
	if _thread != null:
		var result: Dictionary = _thread.wait_to_finish()
		_thread = null
		_busy = false
		_record_process(result)
