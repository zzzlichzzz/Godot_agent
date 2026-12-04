@tool
extends "agent_server_link.gd"
## Selected-page requests use the same queue as opening a chat.

var _startup_probe := false


func find_server_exe_path() -> String:
	var path := preload("linux_setup_process.gd").installed_server()
	if OS.get_name() != "Linux":
		if FileAccess.file_exists(get_script().resource_path.get_base_dir() + "/server_path.txt") or not FileAccess.file_exists(path + ".exe"):
			return super.find_server_exe_path()
		return _prefer_onedir(path + ".exe")
	return path if FileAccess.file_exists(path) else ""


func _server_launch_candidates() -> Array:
	var path := find_server_exe_path()
	if OS.get_name() != "Linux":
		if path != "":
			return [{"executable": path, "args": PackedStringArray(), "cached": false, "source": "navigation"}]
		return super._server_launch_candidates()
	const EXECUTE := FileAccess.UNIX_EXECUTE_OWNER | FileAccess.UNIX_EXECUTE_GROUP | FileAccess.UNIX_EXECUTE_OTHER
	if path == "" or (FileAccess.get_unix_permissions(path) & EXECUTE) == 0:
		return []
	return [{"executable": path, "args": PackedStringArray(["--panel-state", OS.get_user_data_dir()]),
		"cached": false, "source": "navigation"}]


func _use_python_fallback() -> bool:
	return OS.get_name() != "Linux"


func _on_server_wait_tick() -> void:
	if _server_wait_left <= 1:
		_server_wait_left = 0
		super._on_server_wait_tick() # terminal failure, including pending navigation
		return
	_server_wait_left -= 1
	if not _inflight and _queue.is_empty():
		_startup_probe = true
		request("list", {}, false)


func _on_response(result: int, code: int, headers: PackedStringArray, body: PackedByteArray) -> void:
	# A refresh begun before a click must not fail the newer selected-page request.
	# Do not silence a foreground replay: it also has autostart disabled, but no
	# newer navigation waiting behind it, and its failure must reach the panel.
	var superseded_refresh := _kind in ["sites", "list"] and not _autostart_ok and _queue.any(func(action):
		return action.kind in ["sites", "list", "new", "open", "api_providers"] and action.get("allow_autostart", true))
	if (_kind == "titles" or superseded_refresh) and (result != HTTPRequest.RESULT_SUCCESS or code != 200):
		_connect_watch.stop()
		_inflight = false
		_kind = ""
		_extra = {}
		call_deferred("_drain_queue")
		return
	if _startup_probe:
		_startup_probe = false
		_connect_watch.stop()
		_inflight = false
		_kind = ""
		# A probe never navigates, publishes an error, or starts another process.
		# Even an HTTP rejection means the original request can now get its answer.
		if code > 0 and result == HTTPRequest.RESULT_SUCCESS: _on_server_alive()
		call_deferred("_drain_queue")
		return
	if _kind in ["sites", "list"] and _autostart_ok and code == 0 and result != HTTPRequest.RESULT_TIMEOUT:
		_retry_after_server = [{"kind": _kind, "extra": _extra}]
	super._on_response(result, code, headers, body)


func _maybe_autostart_server() -> void:
	if _server_wait_left == 0: super._maybe_autostart_server()


func _on_server_alive() -> void:
	if _server_wait_left == 0: return
	_server_wait_left = 0
	_server_start_deadline_msec = 0
	_server_wait_timer.stop()
	_server_start_attempted = false
	link_status.emit(_t("srv_alive"), "success")
	var pending := _retry_after_server
	_retry_after_server = []
	var refresh := ["sites", "list"]
	for action in pending:
		refresh.erase(action.kind)
		request(action.kind, action.extra, false)
	for kind in refresh: request(kind, {}, false)
	if pending.is_empty(): hide_loading_requested.emit()

func _fire(kind: String, extra: Dictionary, allow_autostart: bool = true) -> void:
	if kind not in ["status", "reload"]:
		super._fire(kind, extra, allow_autostart)
		return
	var url := AgentServer.URL_BROWSER_PAGE_STATUS if kind == "status" else AgentServer.URL_BROWSER_RELOAD
	var body := {"user_data_dir": OS.get_user_data_dir(), "project_root": ProjectSettings.globalize_path("res://"),
		"chat_id": extra.get("chat_id", "")}
	if kind == "reload": body["seq"] = extra.seq
	_kind = kind
	_extra = extra
	_autostart_ok = false
	_inflight = true
	_http.set_http_proxy("", 0)
	if _http.request(url, json_headers(), HTTPClient.METHOD_POST, JSON.stringify(body)) == OK:
		_connect_watch.start(3.0)
	else:
		_on_response(HTTPRequest.RESULT_REQUEST_FAILED, 0, PackedStringArray(), PackedByteArray())


func leave_loading() -> void:
	const NAVIGATION := ["new", "open", "sites", "list", "status", "api_providers"]
	_startup_probe = false
	_retry_after_server.clear()
	_queue = _queue.filter(func(r): return r.kind not in NAVIGATION)
	_server_wait_left = 0
	if _server_wait_timer: _server_wait_timer.stop()
	if _inflight and _kind in NAVIGATION:
		# A late completion on the abandoned node must not finish a newer request.
		_connect_watch.stop()
		_connect_watch.queue_free()
		_http.request_completed.disconnect(_on_response)
		_http.cancel_request()
		_http.queue_free()
		_http = null
		super._ready()
		_kind = ""
		_extra = {}
		_inflight = false
		call_deferred("_drain_queue")
