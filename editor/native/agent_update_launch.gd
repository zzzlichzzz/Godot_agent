@tool
extends Node
## Only blocking filesystem/process primitives run off the editor thread.
## This short-lived root child outlives a disabled dock until its worker is reaped.

signal completed(result: Dictionary)

var _thread: Thread
var _mutex := Mutex.new()
var _cancelled := false
var _cancelable := true


func start(source: String, helper: String, job: String, args: PackedStringArray, fresh: bool, cancelable: bool) -> void:
	_cancelable = cancelable
	_thread = Thread.new()
	var error := _thread.start(_run.bind(source, helper, job, args, fresh))
	if error != OK:
		_thread = null
		completed.emit({"error": "Не удалось запустить фоновую подготовку update helper"})
		queue_free()
		return
	set_process(true)


func cancel() -> void:
	if _cancelable:
		_mutex.lock()
		_cancelled = true
		_mutex.unlock()


func _is_cancelled() -> bool:
	_mutex.lock()
	var value := _cancelled
	_mutex.unlock()
	return value


func _run(source: String, helper: String, job: String, args: PackedStringArray, fresh: bool) -> Dictionary:
	if _is_cancelled():
		return {"cancelled": true}
	if fresh:
		if DirAccess.make_dir_recursive_absolute(job) != OK:
			return {"error": "Не удалось создать внешнее состояние обновления"}
		if DirAccess.copy_absolute(source, helper) != OK:
			return {"error": "Нет bundled updater для этой платформы. Установите полный platform release."}
		if OS.get_name() != "Windows" and FileAccess.set_unix_permissions(helper, 448) != OK:
			return {"error": "Не удалось разрешить запуск update helper"}
	if _is_cancelled():
		return {"cancelled": true}
	for name in ["result.json", "progress.json"]:
		var result_path := job.path_join(name)
		if FileAccess.file_exists(result_path):
			DirAccess.remove_absolute(result_path)
	var pid := OS.create_process(helper, args, false)
	if pid <= 0:
		return {"error": "Не удалось запустить доверенный update helper"}
	return {"pid": pid}


func _process(_delta: float) -> void:
	if _thread == null or _thread.is_alive():
		return
	var result: Dictionary = _thread.wait_to_finish()
	_thread = null
	if _is_cancelled():
		_reap_cancelled(result)
		result = {"cancelled": true}
	completed.emit(result)
	queue_free()


func _reap_cancelled(result: Dictionary) -> void:
	var pid := int(result.get("pid", -1))
	if pid > 0 and OS.is_process_running(pid):
		OS.kill(pid)  # Only the child just created by this job, never a PID file.


func _exit_tree() -> void:
	cancel()
	if _thread != null:
		var result: Dictionary = _thread.wait_to_finish()
		_thread = null
		if _is_cancelled():
			_reap_cancelled(result)
