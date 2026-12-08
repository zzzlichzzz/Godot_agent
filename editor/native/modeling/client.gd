@tool
extends Node
## Separate bounded transport, sharing the existing server/token, never its queue.
signal busy_changed(value: bool)
const JsonExact = preload("json_exact.gd")

var identity: Dictionary = {}
var revision: int = 0
var busy := false
var local_port := 5000
var project_header_name := "X-Modeling-Project"
var _http: HTTPRequest

func _ready() -> void:
	_http = HTTPRequest.new()
	_http.timeout = 30.0
	_http.body_size_limit = 16 * 1024 * 1024
	add_child(_http)

func request(args: Dictionary) -> Dictionary:
	return await post("/modeling/manual",args)

func post(path: String,args: Dictionary,seconds: float = 30.0) -> Dictionary:
	if path not in ["/graphics/manual","/graphics/animation","/graphics/context/prepare","/graphics/context/decision","/modeling/manual","/modeling/context/prepare","/modeling/context/decision","/chat","/chat/stop"]:
		return {"ok":false,"kind":"denied","message":"Недопустимый маршрут modeling UI."}
	if busy:
		return {"ok": false, "kind": "unavailable", "message": "Дождитесь текущей операции."}
	busy = true
	busy_changed.emit(true)
	var project := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	var headers := AgentServer.json_headers()
	headers.append(("X-Graphics-Project" if path.begins_with("/graphics/") else project_header_name) + ": " + project.sha256_text())
	_http.timeout = clampf(seconds,1.0,315.0 if project_header_name == "X-Graphics-Project" else 125.0)
	var error := _http.request(AgentServer.local_url(path,local_port), headers,
		HTTPClient.METHOD_POST, JSON.stringify(args,"",true,true))
	var answer: Dictionary = {}
	if error == OK:
		var response: Array = await _http.request_completed
		if response[0] == HTTPRequest.RESULT_SUCCESS:
			var parsed = JsonExact.parse(response[3].get_string_from_utf8())
			if parsed is Dictionary:
				answer = parsed
	if answer.is_empty():
		answer = {"ok": false, "kind": "unavailable", "message":
			"Сервер недоступен или ответ слишком велик. Проверьте сервер в панели ИИ Агента; повторите явно. Черновик не заменён пустой моделью."}
	busy = false
	busy_changed.emit(false)
	return answer

func command(action: String, extra: Dictionary = {}) -> Dictionary:
	var args := extra.duplicate(true)
	args["action"] = action
	if action not in ["new", "list", "open", "mcp_list"]:
		args["identity"] = identity.duplicate(true)
	if action in ["batch", "undo", "redo", "close", "reopen", "publish_prepare", "publish_confirm", "publish_rollback","bind_chat","mcp_prepare"]:
		args["expected_revision"] = revision
		args["request_id"] = request_id()
	var answer := await request(args)
	if answer.get("ok", false) and action in ["new", "batch", "undo", "redo", "close", "reopen", "open", "publish_confirm", "publish_rollback","bind_chat"]:
		var result: Dictionary = answer["result"]
		identity = result["identity"]
		revision = int(result["summary"]["revision"])
	return answer

func request_id() -> String:
	return "ui_" + Crypto.new().generate_random_bytes(16).hex_encode()

func _exit_tree() -> void:
	if is_instance_valid(_http):
		_http.cancel_request()
