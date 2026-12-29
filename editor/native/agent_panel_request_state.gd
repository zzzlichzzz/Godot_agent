@tool
extends RefCounted

## One primary HTTPRequest per dock. A Stop request and a progress poll can
## overlap it, but their results belong only to the turn that started them.
class Pending:
	var kind: String
	var chat: String
	var navigation: int
	var turn := ""
	var stopping := false
	var new_chat := false
	var polling := false

	func _init(panel, request_kind: String):
		kind = request_kind
		chat = panel._current_chat_id
		navigation = panel._chat_navigation_generation

	func same_view(panel) -> bool:
		return chat == panel._current_chat_id and navigation == panel._chat_navigation_generation


var _active: Pending
var kind: String:
	get: return _active.kind if _active else ""
var cancellable: bool:
	get: return _active != null and not _active.turn.is_empty()
var stopping: bool:
	get: return _active != null and _active.stopping


func send(panel, request_kind: String, url: String, data: Dictionary, with_turn := false) -> int:
	if _active != null or panel._is_network_busy:
		return ERR_BUSY
	var pending := Pending.new(panel, request_kind)
	if with_turn:
		pending.turn = Crypto.new().generate_random_bytes(16).hex_encode()
		data = data.duplicate()
		data["turn_id"] = pending.turn
	var http = panel.http_request
	http.set_http_proxy("", 0)
	var callback := _completed.bind(panel, pending)
	var error: int = http.request_completed.connect(callback, CONNECT_ONE_SHOT)
	if error != OK:
		return error
	_active = pending
	panel._set_ui_busy(true)
	error = http.request(url, panel._json_headers(), HTTPClient.METHOD_POST, panel._policy_json(data))
	if error != OK:
		# Godot emits no request_completed signal on synchronous refusal.
		http.request_completed.disconnect(callback)
		_finish(panel)
	return error


func _finish(panel) -> void:
	_active = null
	panel._set_ui_busy(false)


func _completed(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray,
		panel, pending: Pending) -> void:
	if pending != _active:
		return
	if panel._link:
		panel._link.report_availability(result, code)
	_finish(panel)
	# Never transfer a reply, read grant or preview to another chat. Receipts
	# and editor finalization still need their file synchronization and retries.
	if not pending.same_view(panel):
		match pending.kind:
			"read_decision":
				if panel._view: panel._view.set_meta("requested_grant", "")
				return
			"chat", "continuation", "rename_report", "write_report", "rollback_preview":
				return
			"check_log":
				panel._auto_check = false
				return
			"confirm", "plan_step", "plan_stop", "plan_rollback_chain":
				await panel._on_request_completed(pending.kind, false, result, code, body, false)
				return
	await panel._on_request_completed(pending.kind, pending.new_chat, result, code, body)


func poll_progress(panel, url: String) -> void:
	if _active == null or _active.polling or not _active.same_view(panel) or panel._link == null:
		return
	_active.polling = panel._link.get_now("progress", url)


func take_progress(panel) -> bool:
	if _active == null or not _active.polling:
		return false
	_active.polling = false
	return _active.same_view(panel)


func stop(panel, open_new_chat := false) -> void:
	if not cancellable:
		return
	var pending := _active
	if open_new_chat:
		pending.new_chat = true
	if pending.stopping:
		return
	pending.stopping = true
	panel._refresh_composer_button()
	# A busy chat and ServerLink's short request must not delay Stop.
	var http := HTTPRequest.new()
	http.timeout = 5
	panel.add_child(http)
	var error := http.request(AgentServer.URL_CHAT_STOP, panel._json_headers(), HTTPClient.METHOD_POST,
		panel._policy_json({"turn_id": pending.turn}))
	var delivered := false
	if error == OK:
		var reply: Array = await http.request_completed
		delivered = reply[0] == HTTPRequest.RESULT_SUCCESS and reply[1] == 200
	http.queue_free()
	if not delivered and pending == _active:
		pending.stopping = false
		pending.new_chat = false
		panel._refresh_composer_button()
		if pending.same_view(panel):
			panel._log_error("Не удалось остановить ожидание. Повторите остановку.")
