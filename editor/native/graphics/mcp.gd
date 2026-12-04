@tool
extends Node
## Exact local connection consent. File permission never grants pixel transmission.
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var workspace: Control
var _scope: Dictionary = {}
var _port := 5000
var _client: Node
var _timer: Timer
var _deadline := 0

func _ready() -> void:
	_client = preload("client.gd").new(); add_child(_client)
	_timer = Timer.new(); _timer.wait_time = 0.75; _timer.timeout.connect(_poll); add_child(_timer)

func open() -> void:
	if workspace.client.identity.is_empty(): workspace.status.text = "Сначала создайте рисунок до 64×64."; return
	var answer: Dictionary = await workspace.client.command("mcp_list")
	if not workspace._answer(answer): return
	var rows: Array = answer["result"]["items"]
	var dialog := ConfirmationDialog.new(); dialog.title = "MCP · рисование по этапам"
	dialog.ok_button_text = "Показать пиксельный контекст"
	var box := VBoxContainer.new(); var choice := Ui.choice(box,[])
	for row in rows: choice.add_item(str(row["client"])+" · "+str(row["connection_id"]))
	Ui.label(box,"Только соединения этого проекта и recovery-профиля. Разрешение на запись файлов не разрешает передачу пикселей.",true)
	Ui.style_dialog(dialog,box); add_child(dialog); dialog.get_ok_button().disabled = rows.is_empty()
	dialog.confirmed.connect(func():
		if choice.selected >= 0: await prepare(str(rows[choice.selected]["connection_id"]))
		dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free); Ui.popup(dialog,Vector2i(720,250))
	if rows.is_empty(): workspace.status.text = "Нет MCP-соединений. Подключите stdio с тем же проектом и внешним --state."

func prepare(connection_id: String) -> void:
	var answer: Dictionary = await workspace.client.command("mcp_prepare",{"connection_id":connection_id})
	if not workspace._answer(answer): return
	_scope = answer["result"]["scope"]; _port = workspace.client.local_port
	var shown := _scope.duplicate(true)
	var dialog := ConfirmationDialog.new(); dialog.title = "Разрешить пиксельный контекст этому MCP-клиенту?"
	dialog.ok_button_text = "Разрешить 300 секунд"; dialog.cancel_button_text = "Не передавать"
	var text := TextEdit.new(); text.editable = false; text.custom_minimum_size.y = T.px(310); T.style_input(text)
	text.text = JSON.stringify(shown,"  ")+"\n\nПолучатель видит точные пиксели, индексированные тайлы, маски и PNG выбранного рисунка. Дальнейшего провайдера определяет MCP-клиент. До решения контекст скрыт. 300 секунд / 32 команды; завершённый результат — один Undo, без повторного вопроса. Не другие файлы и не код. Отозвать можно через меню MCP. Галочка файлов не является этим разрешением."
	Ui.style_dialog(dialog,text); add_child(dialog)
	dialog.confirmed.connect(func(): dialog.queue_free(); await decide(true,shown))
	dialog.canceled.connect(func(): dialog.queue_free(); await decide(false,shown))
	Ui.popup(dialog,Vector2i(780,600))

func decide(approved: bool, target: Dictionary = {}) -> Dictionary:
	if target.is_empty(): target = _scope
	if target.is_empty(): return {"ok":false}
	if approved and (workspace.client.identity != target["context"]["identity"] or workspace.client.revision != int(target["context"]["revision"]) or workspace.client.local_port != _port): return {"ok":false,"kind":"stale_plan"}
	var answer: Dictionary = await workspace.client.request({"action":"mcp_decision","identity":target["context"]["identity"],"connection_id":target["connection_id"],"ticket_id":target["ticket_id"],"approved":approved})
	if workspace._answer(answer):
		_timer.stop()
		if approved:
			_client.identity = target["context"]["identity"].duplicate(true); _client.local_port = _port
			_deadline = Time.get_ticks_msec()+300000; _timer.start()
		workspace.status.text = "MCP: разрешены пиксели одного рисунка на 300 секунд / 32 команды. Готовый результат применится одним Undo." if approved else "MCP-пиксели отозваны. Уже применённую работу можно отменить Undo."
	return answer

func _poll() -> void:
	if _scope.is_empty() or _client.busy or workspace._working or workspace.client.busy: return
	if Time.get_ticks_msec() >= _deadline or workspace.client.local_port != _port or workspace.client.identity != _scope["context"]["identity"]:
		cancel(); _timer.stop(); return
	var answer: Dictionary = await _client.command("state")
	if answer.get("ok",false) and int(answer["result"]["revision"]) != workspace.client.revision:
		_timer.stop(); await workspace.refresh(); await workspace.publication.save_changes_if_allowed()

func revoke() -> void:
	_timer.stop(); await decide(false)

func cancel() -> void:
	if is_instance_valid(_timer): _timer.stop()
	if _scope.is_empty(): return
	var headers := AgentServer.json_headers()
	var project := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	headers.append("X-Graphics-Project: "+project.sha256_text())
	preload("../modeling/detached_request.gd").send(Engine.get_main_loop().root,AgentServer.local_url("/graphics/manual",_port),headers,{"action":"mcp_decision","identity":_scope["context"]["identity"],"connection_id":_scope["connection_id"],"ticket_id":_scope["ticket_id"],"approved":false})
	_scope = {}

func _exit_tree() -> void:
	cancel()
