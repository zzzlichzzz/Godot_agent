@tool
extends Node
## Separate animation connection and disclosed consent. File permission is not AI permission.
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var workspace: Control
var _scope: Dictionary = {}
var _port := 5000
var _client: Node
var _timer: Timer
var _deadline := 0

func _ready() -> void:
	_client = preload("animation_client.gd").new(); add_child(_client)
	_timer = Timer.new(); _timer.wait_time = 0.75; _timer.timeout.connect(_poll); add_child(_timer)

func open() -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	workspace.stop_playback()
	var answer: Dictionary = await workspace.client.command("mcp_list")
	if not workspace._answer(answer): return
	var rows: Array = answer["result"]["items"]
	var dialog := ConfirmationDialog.new(); dialog.title = "MCP · пиксельная анимация"
	dialog.ok_button_text = "Показать передаваемый контекст"
	var box := VBoxContainer.new(); var choice := Ui.choice(box, [])
	for row in rows: choice.add_item(str(row["client"]) + " · " + str(row["connection_id"]))
	Ui.label(box, "Отдельное соединение анимации этого проекта и recovery-профиля. Не статичный рисунок, не код и не файлы игры.", true)
	Ui.style_dialog(dialog, box); add_child(dialog); dialog.get_ok_button().disabled = rows.is_empty()
	dialog.confirmed.connect(func():
		if choice.selected >= 0: await prepare(str(rows[choice.selected]["connection_id"]))
		dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free); Ui.popup(dialog, Vector2i(740, 260))
	if rows.is_empty(): workspace.status.text = "Нет animation MCP-соединений: подключите stdio с тем же проектом и --state."

func prepare(connection_id: String) -> void:
	var answer: Dictionary = await workspace.client.command("mcp_prepare", {"connection_id":connection_id})
	if not workspace._answer(answer): return
	_scope = answer["result"]["scope"]; _port = workspace.client.local_port
	var shown := _scope.duplicate(true)
	var dialog := ConfirmationDialog.new(); dialog.title = "Разрешить кадры этой анимации этому MCP-клиенту?"
	dialog.ok_button_text = "Разрешить 300 секунд"; dialog.cancel_button_text = "Не передавать"
	var text := TextEdit.new(); text.editable = false; text.custom_minimum_size.y = T.px(310); T.style_input(text)
	text.text = JSON.stringify(shown, "  ") + "\n\nПередаются точные RGBA кадры выбранной анимации, палитра, длительности, PNG и contact sheet. Получатель и дальнейший провайдер определяются MCP-клиентом; endpoint не аттестован. До согласия контекст скрыт. 300 секунд / 32 команды, без продления. Только полностью просмотренный результат применяется одним Undo, без второго вопроса. Без записи файлов игры. Отозвать можно кнопкой. Файловый переключатель не является этим согласием."
	Ui.style_dialog(dialog, text); add_child(dialog)
	dialog.confirmed.connect(func(): dialog.queue_free(); await decide(true, shown))
	dialog.canceled.connect(func(): dialog.queue_free(); await decide(false, shown))
	Ui.popup(dialog, Vector2i(800, 620))

func decide(approved: bool, target: Dictionary = {}) -> Dictionary:
	if target.is_empty(): target = _scope
	if target.is_empty(): return {"ok":false}
	if approved and (workspace.client.identity != target["context"]["identity"] or workspace.client.revision != int(target["context"]["revision"]) or workspace.client.local_port != _port):
		return {"ok":false, "kind":"stale_plan"}
	var answer: Dictionary = await workspace.client.request({"action":"mcp_decision", "identity":target["context"]["identity"],
		"connection_id":target["connection_id"], "ticket_id":target["ticket_id"], "approved":approved})
	if workspace._answer(answer):
		_timer.stop()
		if approved:
			_client.identity = target["context"]["identity"].duplicate(true); _client.local_port = _port
			_deadline = Time.get_ticks_msec() + 300000; _timer.start()
		workspace.status.text = "MCP: кадры одной анимации, 300 секунд / 32 команды. Offer — один Undo, без игровых файлов." if approved else "Animation MCP отозван; применённый результат можно отменить Undo."
	return answer

func _poll() -> void:
	if _scope.is_empty() or _client.busy or workspace._working or workspace.client.busy: return
	if Time.get_ticks_msec() >= _deadline or workspace.client.local_port != _port or workspace.client.identity != _scope["context"]["identity"]:
		cancel(); return
	var answer: Dictionary = await _client.command("state")
	if answer.get("ok", false) and int(answer["result"]["revision"]) != workspace.client.revision:
		_timer.stop(); await workspace.refresh()

func revoke() -> void:
	_timer.stop(); await decide(false)

func cancel() -> void:
	if is_instance_valid(_timer): _timer.stop()
	if _scope.is_empty(): return
	var headers := AgentServer.json_headers()
	var project := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	headers.append("X-Graphics-Project: " + project.sha256_text())
	preload("../modeling/detached_request.gd").send(Engine.get_main_loop().root,
		AgentServer.local_url("/graphics/animation", _port), headers, {"action":"mcp_decision", "identity":_scope["context"]["identity"],
		"connection_id":_scope["connection_id"], "ticket_id":_scope["ticket_id"], "approved":false})
	_scope = {}

func _exit_tree() -> void:
	cancel()
