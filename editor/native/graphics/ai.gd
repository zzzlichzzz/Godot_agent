@tool
extends Node
## Native consent/controller only. The shared assistant and Graphics owner do the work.
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var workspace: Control
var running := false
var _client: Node
var _scope: Dictionary = {}
var _port := 5000
var _stopping := false

func _ready() -> void:
	_client = preload("client.gd").new(); add_child(_client)

func open() -> void:
	if running or workspace._working: return
	var chat: String = workspace.selected_chat_id()
	if workspace.client.identity.is_empty() or chat.is_empty():
		workspace.status.text = "Создайте рисунок до 64×64 и выберите чат в панели агента."
		return
	if workspace.client.identity.get("chat_id","") != chat:
		var bind := ConfirmationDialog.new(); bind.title = "Привязать рисунок к выбранному чату?"
		bind.dialog_text = "Пиксели и история сохранятся. Старые AI/MCP-разрешения потеряют силу. Передача изображения пока не разрешается."
		bind.ok_button_text = "Привязать чат"; Ui.style_dialog(bind); add_child(bind)
		bind.confirmed.connect(func():
			var answer: Dictionary = await workspace.client.command("bind_chat",{"chat_id":chat})
			bind.queue_free()
			if workspace._answer(answer): await workspace.refresh(); open())
		bind.canceled.connect(bind.queue_free); Ui.popup(bind,Vector2i(620,230)); return
	var dialog := ConfirmationDialog.new(); dialog.title = "Нарисовать по этапам · AI"
	dialog.ok_button_text = "Показать контекст и получателя"
	var box := VBoxContainer.new()
	Ui.label(box,"Укажите персонажа, вид, позу и направление света. AI создаст отдельные силуэт, базовые цвета, тени, свет и детали. До готового результата рабочий рисунок не меняется.",true)
	var prompt := TextEdit.new(); prompt.custom_minimum_size.y = T.px(150); T.style_input(prompt); box.add_child(prompt)
	Ui.style_dialog(dialog,box); add_child(dialog)
	dialog.confirmed.connect(func():
		var message := prompt.text.strip_edges(); dialog.queue_free()
		if not message.is_empty(): await prepare(message))
	dialog.canceled.connect(dialog.queue_free); Ui.popup(dialog,Vector2i(720,340))

func prepare(message: String) -> void:
	if running or workspace._working: return
	_client.local_port = workspace.client.local_port; _port = _client.local_port
	var identity: Dictionary = workspace.client.identity.duplicate(true)
	var answer: Dictionary = await _client.post("/graphics/context/prepare",{"identity":identity,"expected_revision":workspace.client.revision})
	if not workspace._answer(answer): return
	_scope = answer["ticket"]
	var shown := _scope.duplicate(true)
	var dialog := ConfirmationDialog.new(); dialog.title = "Отдельное разрешение на пиксели для AI"
	dialog.ok_button_text = "Разрешить этот ход"; dialog.cancel_button_text = "Не передавать"
	var text := TextEdit.new(); text.editable = false; text.custom_minimum_size.y = T.px(300); T.style_input(text)
	text.text = JSON.stringify(shown,"  ")+"\n\nПолучателю будут доступны точные пиксели выбранного рисунка как индексированный RGBA-текст, палитра, роли и маски. Не другие документы, код или файлы. До 32 команд / 300 секунд. Готовая работа применится одним Undo. Запись файлов контролируется отдельной галочкой. Отмена/Стоп отключает этот ход."
	Ui.style_dialog(dialog,text); add_child(dialog)
	dialog.confirmed.connect(func(): dialog.queue_free(); await decide(true,shown,message))
	dialog.canceled.connect(func(): dialog.queue_free(); await decide(false,shown,message))
	Ui.popup(dialog,Vector2i(780,570))

func decide(approved: bool, shown: Dictionary, message: String) -> void:
	if approved and (workspace.client.identity != shown["context"]["identity"] or workspace.client.revision != int(shown["context"]["revision"]) or workspace.client.local_port != _port or workspace.selected_chat_id() != shown["context"]["identity"]["chat_id"]):
		workspace.status.text = "Рисунок, чат или порт изменился. Подготовьте новый ход."; return
	var answer: Dictionary = await _client.post("/graphics/context/decision",{"ticket_id":shown["ticket_id"],"approved":approved})
	if not workspace._answer(answer) or not approved: return
	running = true; _stopping = false; workspace.canvas.cancel_gesture(); workspace.canvas.blocked = true
	workspace.status.text = "AI рисует по этапам: силуэт → области → тени/свет → проверка. Стоп не применяет незавершённую работу."
	answer = await _client.post("/chat",{"message":message,"chat_id":shown["context"]["identity"]["chat_id"],"allow_read":true,"max_turns":32,"graphics":{"ticket_id":shown["ticket_id"]}},310.0)
	running = false; workspace.canvas.blocked = false
	if workspace._answer(answer):
		await workspace.refresh()
		if not _stopping: await workspace.publication.save_changes_if_allowed()

func stop() -> void:
	if not running or _stopping: return
	_stopping = true
	var stop_client := preload("client.gd").new(); add_child(stop_client); stop_client.local_port = _port
	await stop_client.post("/chat/stop",{})
	stop_client.queue_free(); workspace.status.text = "Останавливаю AI. Незавершённый черновик не заменяет рисунок."

func _process(_delta: float) -> void:
	if running and not _scope.is_empty():
		if workspace.client.identity != _scope["context"]["identity"] or workspace.client.local_port != _port or workspace.selected_chat_id() != _scope["context"]["identity"]["chat_id"]: stop()

func _exit_tree() -> void:
	if not running: return
	var headers := AgentServer.json_headers()
	var project := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	headers.append("X-Graphics-Project: "+project.sha256_text())
	preload("../modeling/detached_request.gd").send(Engine.get_main_loop().root,AgentServer.local_url("/chat/stop",_port),headers,{})
