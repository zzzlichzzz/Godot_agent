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
var _budget_label: Label
var _last_status := "unavailable"
var _local_state := "idle"
var _expires_at := 0.0
var _remaining_commands = null
var _last_error := ""
var _prepare_epoch := 0
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func _ready() -> void:
	_poll_client = load(get_script().resource_path.get_base_dir().path_join("client.gd")).new()
	add_child(_poll_client)
	_timer = Timer.new()
	_timer.wait_time = 0.75
	_timer.timeout.connect(_poll)
	add_child(_timer)

func attach_budget_label() -> void:
	_budget_label = Ui.label(workspace,"",true)
	_budget_label.tooltip_text = "Статус согласия — из последнего native ответа, не live-статус MCP-задания. Время приблизительно по server expires_at и локальным часам. Точный доступный бюджет команд читает MCP-клиент в godot-agent://modeling/connection → remaining_commands."
	_update_budget_label()

func budget_status() -> Dictionary:
	var remaining = null
	var local := _local_state
	if _last_status in ["approved","offered"] and _deadline>0 and local!="identity_changed":
		remaining = maxf(0.0,float(_deadline-Time.get_ticks_msec())/1000.0)
		if remaining<=0: local = "expired_locally"
	return {"status":_last_status,"local_state":local,"expires_at":_expires_at if _expires_at>0 else null,
		"remaining_seconds":remaining,"remaining_commands":_remaining_commands,"last_error":_last_error,
		"command_budget_source":"godot-agent://modeling/connection → remaining_commands",
		"operation_status":null}

func _observe(answer: Dictionary) -> void:
	var result: Dictionary = answer.get("result",{})
	_last_status = str(result.get("status","unavailable"))
	_expires_at = float(result.get("expires_at",0))
	_remaining_commands = result.get("remaining_commands",null)
	_local_state = "observed"
	_last_error = ""
	_deadline = 0
	if _last_status in ["approved","offered"] and _expires_at>0:
		# Replaying approval keeps the server expiry; it never creates another 120s.
		_deadline = Time.get_ticks_msec()+int(maxf(0.0,_expires_at-Time.get_unix_time_from_system())*1000.0)
	_update_budget_label()

func _process(_delta: float) -> void:
	if _deadline>0: _update_budget_label()

func _update_budget_label() -> void:
	if not is_instance_valid(_budget_label): return
	var snapshot := budget_status()
	var remaining: String = "недоступно" if snapshot.remaining_seconds==null else "≈%.0f с (expires_at, локальные часы)" % snapshot.remaining_seconds
	var commands: String = "недоступен здесь; MCP resource.remaining_commands" if snapshot.remaining_commands==null else str(snapshot.remaining_commands)+" (последний ответ)"
	_budget_label.text = "MCP · последнее согласие: %s · локально: %s · время: %s · остаток команд: %s · статус задания: недоступен%s" % [
		snapshot.status,snapshot.local_state,remaining,commands," · "+_last_error if not _last_error.is_empty() else ""]

func _poll() -> void:
	if _poll_client.busy or workspace._working or workspace.client.busy: return
	if workspace.client.identity != _scope.get("context",{}).get("identity",{}):
		_timer.stop(); _local_state = "identity_changed"; _update_budget_label(); return
	if Time.get_ticks_msec() >= _deadline:
		_timer.stop()
		if workspace.consent.renew_mcp(_scope["context"]["identity"],_scope["recipient"]):
			await prepare(_scope["connection_id"],true)
		return
	var answer: Dictionary = await _poll_client.command("state")
	if not is_inside_tree(): return
	if not answer.get("ok",false):
		_last_error = "наблюдение не удалось: "+str(answer.get("kind","unavailable")); _update_budget_label(); return
	if int(answer["result"]["summary"]["revision"]) != workspace.client.revision:
		var refreshed: Dictionary = await workspace.refresh()
		if refreshed.get("ok",false): await workspace.publication.save_changes_if_allowed()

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

func prepare(connection_id: String, continue_previous: bool = false) -> void:
	_prepare_epoch += 1
	var stamp: int = workspace.consent.generation
	var binding := {"epoch":_prepare_epoch}
	if continue_previous and not _scope.is_empty():
		binding.merge({"stamp":stamp,"scope":_scope.duplicate(true),
			"port":workspace.client.local_port,"selection":workspace._selection.duplicate(),
			"revision":workspace.client.revision,"connection_id":connection_id})
	var fields := ["id","name","type","parent","position","basis","geometry","pivot","material","visible","locked","animations"]
	var args := {"connection_id":connection_id,"ids":workspace._selection.duplicate(),"fields":fields,
		"continue_previous":continue_previous}
	var answer: Dictionary = await workspace.client.command("mcp_prepare",args)
	# Only retry transient preparation, never approval or a fresh/manual request.
	# A stopped poll timer must not turn one busy response into permanent silence.
	for retry in range(2):
		if answer.get("ok",false) or answer.get("kind","") not in ["conflict","unavailable"]: break
		if not continue_previous or not _retry_allowed(binding): break
		await get_tree().create_timer(float(retry+1)).timeout
		if not _retry_allowed(binding): break
		answer = await workspace.client.command("mcp_prepare",args)
		if not _retry_allowed(binding): return
	if not is_inside_tree() or _prepare_epoch != binding.epoch: return
	if not workspace._answer(answer): return
	_scope = answer["result"]["scope"]
	_observe(answer)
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
	if _scope.has("continuation"):
		text.text += "\n\nПродолжение только указанного существующего черновика: его ревизия и digest зафиксированы выше. Новый ticket даёт отдельные 120 секунд и 8 команд; содержимое, исходная рабочая модель и её Undo не меняются."
	Ui.style_dialog(_dialog,text)
	add_child(_dialog)
	var shown_dialog := _dialog
	_dialog.confirmed.connect(func(): await decide(true,shown_scope))
	_dialog.canceled.connect(func(): await decide(false,shown_scope); shown_dialog.queue_free())
	Ui.popup(_dialog,Vector2i(760,600))

func _retry_allowed(binding: Dictionary) -> bool:
	if not binding.has("scope"): return false
	if not is_inside_tree() or not is_instance_valid(workspace): return false
	if _prepare_epoch != binding.epoch or workspace._working or workspace.client.busy: return false
	var scope: Dictionary = binding.scope
	var identity: Dictionary = scope.get("context",{}).get("identity",{})
	if identity.is_empty() or scope.get("connection_id","") != binding.connection_id: return false
	if _scope != scope or workspace.consent.generation != binding.stamp: return false
	if workspace.client.identity != identity or workspace.client.local_port != binding.port: return false
	if workspace._selection != binding.selection or workspace.client.revision != binding.revision: return false
	return workspace.consent.renew_mcp(identity,scope.get("recipient",{}))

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
		_observe(answer)
		var usable: bool = approved and _last_status in ["approved","offered"] and _deadline>Time.get_ticks_msec()
		if usable:
			_poll_client.identity = target["context"]["identity"].duplicate(true)
			_poll_client.local_port = _port
			_timer.start()
		if not approved:
			workspace.status.text = "MCP-согласие отозвано. Новые результаты не применяются; уже применённый можно отменить Undo."
		elif usable:
			workspace.status.text = "MCP: согласие %s; срок — по expires_at, точный остаток команд — MCP resource.remaining_commands. Готовый результат применится одним Undo. Файлы — отдельно." % _last_status
		else:
			workspace.status.text = "MCP: последнее согласие %s сейчас не действует (локально: %s). Подготовьте новый контекст и согласие. Исторический expires_at не продлён; новые результаты не ожидаются." % [_last_status,budget_status().local_state]
	else:
		_last_error = "решение не подтверждено: "+str(answer.get("kind","unavailable")); _update_budget_label()
	return answer

func revoke() -> void:
	workspace.consent.disable()
	await decide(false)

func cancel() -> void:
	_prepare_epoch += 1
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
