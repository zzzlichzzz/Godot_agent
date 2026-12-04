@tool
extends Node
## Reuses the existing chat/provider loop. Only a server-owned ticket can send context.
var workspace: Control
var client: Node
var turn_id := ""
var _prompt: TextEdit
var _scope: Dictionary = {}
var _preview_node: Node
var _proposed: Dictionary = {}
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func _ready() -> void:
	client = load(get_script().resource_path.get_base_dir().path_join("client.gd")).new()
	add_child(client)

func _sync() -> bool:
	if client.busy or not turn_id.is_empty():
		workspace.status.text = "Дождитесь AI-цикла или остановите его."
		return false
	if workspace.client.identity.is_empty():
		workspace.status.text = "Сначала создайте или откройте модель."
		return false
	client.local_port = workspace.client.local_port
	client.identity = workspace.client.identity.duplicate(true)
	client.revision = workspace.client.revision
	return true

func ask() -> void:
	if not _sync(): return
	var chat: String = workspace.selected_chat()
	if chat == "manual":
		workspace.status.text = "Выберите существующий чат и его провайдера в панели ИИ Агента. Никакие данные не отправлены."
		return
	if client.identity.get("chat_id") != chat:
		var bind := ConfirmationDialog.new()
		bind.title = "Связать модель с выбранным чатом?"
		bind.dialog_text = "Геометрия сохранится. Старая session identity и её AI-предложения станут недействительны. Файловые квитанции другого чата не переносятся."
		T.style_dialog(bind)
		add_child(bind)
		bind.confirmed.connect(func():
			var answer: Dictionary = await workspace.client.command("bind_chat",{"chat_id":chat})
			if workspace._answer(answer): await workspace.refresh(); ask())
		bind.canceled.connect(bind.queue_free)
		Ui.popup(bind,Vector2i(540,200))
		return
	var dialog := ConfirmationDialog.new()
	dialog.title = "Задание для выбранного чата — пока без передачи данных"
	dialog.ok_button_text = "Запустить ИИ" if workspace.consent.toggle.button_pressed else "Показать контекст и получателя"
	_prompt = TextEdit.new()
	_prompt.custom_minimum_size = Vector2(0,T.px(160))
	_prompt.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	T.style_input(_prompt)
	_prompt.placeholder_text = "Например: создай сундук 1.2 × 0.8 × 0.8 м, низ Y=0, четыре симметричные ножки, отдельные крышка и обручи."
	Ui.style_dialog(dialog,_prompt)
	add_child(dialog)
	dialog.confirmed.connect(func():
		var text := _prompt.text.strip_edges()
		if text.is_empty(): workspace.status.text = "Введите задание."; return
		await _prepare(text))
	dialog.canceled.connect(dialog.queue_free)
	Ui.popup(dialog,Vector2i(620,260))

func _prepare(text: String) -> void:
	if not _sync(): return
	var stamp: int = workspace.consent.generation
	var fields := ["id","name","type","parent","position","basis","geometry","pivot","material","visible","locked"]
	var answer: Dictionary = await client.post("/modeling/context/prepare",{
		"identity":client.identity,"expected_revision":client.revision,
		"ids":workspace._selection.duplicate(),"fields":fields})
	if not workspace._answer(answer): return
	_scope = answer["ticket"]
	var shown_ticket: String = _scope["ticket_id"]
	var mode: String = workspace.consent.mode(_scope["context"]["identity"],_scope["recipient"],"panel",stamp)
	if mode != "manual":
		await _decide_context(mode == "automatic",text,shown_ticket,stamp)
		return
	var dialog := ConfirmationDialog.new()
	dialog.title = "Однократное согласие на текстовый modeling context"
	dialog.ok_button_text = "Передать и запустить ИИ"
	dialog.cancel_button_text = "Не передавать"
	var view := TextEdit.new()
	view.editable = false
	view.custom_minimum_size = Vector2(0,T.px(280))
	T.style_input(view)
	view.text = "Задание:\n" + text + "\n\nТочный текстовый контекст и получатель:\n" + JSON.stringify(answer,"  ") + "\n\nИзображения не передаются. Готовый результат автоматически изменит рабочую модель одним Undo, без дополнительного диалога. Незаконченные попытки изолированы. Сохранение/экспорт файлов — отдельно. Согласие — на один ограниченный цикл; закрытие/отказ отключает передачу."
	Ui.style_dialog(dialog,view)
	add_child(dialog)
	dialog.confirmed.connect(func(): await _decide_context(true,text,shown_ticket))
	dialog.canceled.connect(func(): await _decide_context(false,text,shown_ticket); dialog.queue_free())
	Ui.popup(dialog,Vector2i(760,540))

func _decide_context(approved: bool,text: String, shown_ticket: String = "", stamp: int = -1) -> void:
	var ticket: String = shown_ticket if not shown_ticket.is_empty() else _scope.get("ticket_id","")
	var answer: Dictionary = await client.post("/modeling/context/decision",{"ticket_id":ticket,"approved":approved})
	if not workspace._answer(answer) or not approved: return
	if stamp >= 0 and workspace.consent.mode(_scope["context"]["identity"],_scope["recipient"],"panel",stamp) != "automatic":
		await client.post("/modeling/context/decision",{"ticket_id":ticket,"approved":false})
		return
	turn_id = Crypto.new().generate_random_bytes(16).hex_encode()
	workspace.status.text = "ИИ: навык → изолированный draft → диагностика → автоприменение готового результата (до 8 раундов / 120 с). Один Undo отменит весь результат."
	var result: Dictionary = await client.post("/chat",{"message":text,"chat_id":client.identity["chat_id"],
		"turn_id":turn_id,"max_turns":8,"modeling":{"ticket_id":ticket}},125.0)
	turn_id = ""
	if not workspace._answer(result): return
	if result.get("state") == "modeling_applied":
		await workspace.refresh()
		workspace.status.text += " · AI-результат применён автоматически. Один Undo отменит его целиком; файлы не изменены."
		await workspace.publication.save_changes_if_allowed()
	else:
		workspace.status.text = str(result.get("answer",result.get("response","ИИ остановлен без применения результата.")))

func show_proposal(proposal: Dictionary) -> void:
	_proposed = proposal.duplicate(true)
	var state: Dictionary = await client.command("draft_state",{"draft_id":proposal["draft_id"]})
	if not workspace._answer(state): return
	var directory: String = get_script().resource_path.get_base_dir()
	_preview_node = load(directory.path_join("proposal.gd")).new()
	_preview_node.workspace = workspace
	_preview_node.client = client
	add_child(_preview_node)
	await _preview_node.show_draft(state["result"])
	_preview_node.decided.connect(_decide_proposal)

func _decide_proposal(approved: bool) -> void:
	var answer: Dictionary = await client.request({"action":"draft_accept" if approved else "draft_reject",
		"identity":client.identity,"expected_revision":_proposed["base_revision"],
		"draft_id":_proposed["draft_id"],"request_id":client.request_id()})
	if workspace._answer(answer):
		_preview_node.queue_free()
		await workspace.refresh()
		workspace.status.text += " · AI-предложение принято одним undo." if approved else " · AI-предложение отклонено; рабочая модель не изменена."

func recover() -> void:
	if not _sync(): return
	var answer: Dictionary = await client.command("draft_list",{"offset":0,"limit":100})
	if not workspace._answer(answer): return
	var choose := ConfirmationDialog.new()
	choose.title = "Локальные AI-черновики этой сессии"
	var form := VBoxContainer.new()
	var options := Ui.choice(form,[])
	var rows: Array = answer["result"]["items"]
	for row in rows: options.add_item("%s · %s · rev %d" % [row["draft_id"],row["status"],row["summary"]["revision"]])
	Ui.style_dialog(choose,form)
	choose.get_ok_button().disabled = rows.is_empty()
	add_child(choose)
	choose.confirmed.connect(func():
		await show_proposal(rows[options.selected]))
	choose.canceled.connect(choose.queue_free)
	Ui.popup(choose,Vector2i(650,180))

func stop() -> void:
	if turn_id.is_empty(): return
	_send_stop(turn_id)
	workspace.status.text = "Отмена запрошена. Поздний ответ не вправе менять draft; файлы не затрагиваются."

func _send_stop(id: String) -> void:
	# Detached, bounded one-shot survives plugin teardown just long enough to cancel its own turn.
	load(get_script().resource_path.get_base_dir().path_join("detached_request.gd")).send(
		Engine.get_main_loop().root,AgentServer.local_url("/chat/stop",client.local_port),
		AgentServer.json_headers(),{"turn_id":id})

func _exit_tree() -> void:
	if not turn_id.is_empty(): _send_stop(turn_id)
