@tool
extends Node
## Explicit consent to one local external connection; never a provider executor.
var workspace: Control
var _scope: Dictionary = {}
var _port := 5000
var _dialog: ConfirmationDialog
var _poll_client: Node
var _timer: Timer
var _deadline := 0
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func _ready() -> void:
	_poll_client = load(get_script().resource_path.get_base_dir().path_join("client.gd")).new()
	add_child(_poll_client)
	_timer = Timer.new()
	_timer.wait_time = 0.75
	_timer.timeout.connect(_poll)
	add_child(_timer)

func _poll() -> void:
	if _poll_client.busy or workspace._working or workspace.client.busy: return
	if workspace.client.identity != _scope.get("context",{}).get("identity",{}): _timer.stop(); return
	if Time.get_ticks_msec() >= _deadline:
		_timer.stop()
		if workspace.consent.renew_mcp(_scope["context"]["identity"],_scope["recipient"]):
			await prepare(_scope["connection_id"])
		return
	var answer: Dictionary = await _poll_client.command("state")
	if not is_inside_tree() or not answer.get("ok",false): return
	if int(answer["result"]["summary"]["revision"]) != workspace.client.revision:
		await workspace.refresh()
		await workspace.publication.save_changes_if_allowed()

func open() -> void:
	if workspace.client.identity.is_empty():
		workspace.status.text = "Сначала создайте или откройте модель."
		return
	var answer: Dictionary = await workspace.client.command("mcp_list")
	if not workspace._answer(answer): return
	var rows: Array = answer["result"]["items"]
	var dialog := ConfirmationDialog.new()
	dialog.title = "Выберите подключённого локального MCP-клиента"
	dialog.ok_button_text = "Показать точный контекст"
	var form := VBoxContainer.new()
	var options := Ui.choice(form,[])
	for row in rows:
		options.add_item(str(row["client"]) + " · " + str(row["connection_id"]))
	Ui.style_dialog(dialog,form)
	dialog.get_ok_button().disabled = rows.is_empty()
	add_child(dialog)
	dialog.confirmed.connect(func():
		if options.selected >= 0: await prepare(str(rows[options.selected]["connection_id"]))
		dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	Ui.popup(dialog,Vector2i(700,160))
	if rows.is_empty(): workspace.status.text = "Нет MCP-соединений этого проекта и recovery-профиля. Подключите stdio MCP с тем же внешним --state."

func prepare(connection_id: String) -> void:
	var stamp: int = workspace.consent.generation
	var fields := ["id","name","type","parent","position","basis","geometry","pivot","material","visible","locked"]
	var answer: Dictionary = await workspace.client.command("mcp_prepare",{
		"connection_id":connection_id,"ids":workspace._selection.duplicate(),"fields":fields})
	if not workspace._answer(answer): return
	_scope = answer["result"]["scope"]
	var shown_scope := _scope.duplicate(true)
	_port = workspace.client.local_port
	var mode: String = workspace.consent.mode(_scope["context"]["identity"],_scope["recipient"],"mcp",stamp)
	if mode != "manual":
		await decide(mode == "automatic",shown_scope,stamp)
		return
	_dialog = ConfirmationDialog.new()
	_dialog.title = "Отдельное согласие на текстовый контекст для MCP"
	_dialog.ok_button_text = "Разрешить этому соединению"
	_dialog.cancel_button_text = "Не передавать"
	var text := TextEdit.new()
	text.editable = false
	text.custom_minimum_size = Vector2(0,T.px(280))
	T.style_input(text)
	text.text = "Точный контекст и получатель:\n" + JSON.stringify(_scope,"  ") + "\n\nДальнейшего провайдера выбирает MCP-клиент, сервер не удостоверяет его endpoint. Изображения не передаются. До решения ресурс НЕ отдаёт контекст клиенту.\n\n120 секунд, до 8 команд. Попытки изолированы; готовый draft_offer автоматически применит результат к рабочей модели одним Undo, без дополнительного диалога. Сохранение/экспорт файлов не разрешены. Отказ, «Отозвать MCP» или закрытие отключают это разрешение."
	Ui.style_dialog(_dialog,text)
	add_child(_dialog)
	var shown_dialog := _dialog
	_dialog.confirmed.connect(func(): await decide(true,shown_scope))
	_dialog.canceled.connect(func(): await decide(false,shown_scope); shown_dialog.queue_free())
	Ui.popup(_dialog,Vector2i(760,600))

func decide(approved: bool, shown_scope: Dictionary = {}, stamp: int = -1) -> Dictionary:
	var target := _scope if shown_scope.is_empty() else shown_scope
	if target.is_empty(): return {"ok":false,"kind":"not_found"}
	var answer: Dictionary = await workspace.client.request({"action":"mcp_decision",
		"identity":target["context"]["identity"],"connection_id":target["connection_id"],
		"ticket_id":target["ticket_id"],"approved":approved})
	if approved and stamp >= 0 and workspace.consent.mode(target["context"]["identity"],target["recipient"],"mcp",stamp) != "automatic":
		return await decide(false,target)
	if workspace._answer(answer):
		_timer.stop()
		if approved:
			_poll_client.identity = target["context"]["identity"].duplicate(true)
			_poll_client.local_port = _port
			_deadline = Time.get_ticks_msec() + 120000
			_timer.start()
		workspace.status.text = "MCP: 120 секунд; готовый результат применится автоматически одним Undo. Файлы — отдельно." if approved else "MCP-согласие отозвано. Новые результаты не применяются; уже применённый можно отменить Undo."
	return answer

func revoke() -> void:
	workspace.consent.disable()
	await decide(false)

func cancel() -> void:
	if is_instance_valid(_timer): _timer.stop()
	if _scope.is_empty(): return
	# Bounded detached revoke survives UI teardown; no mutation/publication authority.
	var project := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	var headers := AgentServer.json_headers()
	headers.append("X-Modeling-Project: " + project.sha256_text())
	load(get_script().resource_path.get_base_dir().path_join("detached_request.gd")).send(
		Engine.get_main_loop().root,AgentServer.local_url("/modeling/manual",_port),headers,{"action":"mcp_decision",
		"identity":_scope["context"]["identity"],"connection_id":_scope["connection_id"],
		"ticket_id":_scope["ticket_id"],"approved":false})

func _exit_tree() -> void:
	cancel()
