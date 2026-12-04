@tool
extends Node
## In-memory native user choice. Server tickets and effect authority stay unchanged.
var workspace: Control
var toggle: CheckButton
var generation := 0
var _binding: Dictionary = {}
var _recipients: Dictionary = {}

func add_toggle(parent: Control) -> void:
	toggle = CheckButton.new()
	toggle.text = "Без запросов в этом чате"
	toggle.tooltip_text = "Я разрешаю передавать текстовую геометрию этой модели выбранному AI/MCP и автоматически применять готовый результат одним Undo. Новые ограниченные MCP-циклы запускаются без диалогов. Только текущие чат, модель, порт и получатель; до выключения или закрытия вкладки. Передача изображений и команды не разрешаются. Запись файлов управляется отдельно переключателем «Файлы без подтверждений»."
	parent.add_child(toggle)
	toggle.toggled.connect(_changed)

func _current() -> Dictionary:
	return {"identity":workspace.client.identity.duplicate(true),
		"chat":workspace.selected_chat(),"port":workspace.client.local_port}

func _changed(enabled: bool) -> void:
	generation += 1
	_binding.clear()
	_recipients.clear()
	if enabled:
		var current := _current()
		if current["identity"].is_empty() or current["identity"].get("chat_id") != current["chat"]:
			toggle.set_pressed_no_signal(false)
			workspace.status.text = "Сначала откройте модель, связанную с текущим чатом. Данные не переданы."
			return
		_binding = current
		workspace.status.text = "Без запросов: текст этой модели → выбранный AI/MCP; готовый результат — один Undo. Файлы требуют отдельного решения. Переключатель отключает режим."
	else:
		workspace.ai.stop()
		workspace.mcp.cancel()
		workspace.status.text = "Автосогласие выключено; активный ИИ остановлен, MCP отозван."

func disable() -> void:
	if toggle.button_pressed: toggle.button_pressed = false

func _process(_delta: float) -> void:
	if is_instance_valid(toggle) and toggle.button_pressed and _binding != _current():
		disable()

func mode(identity: Dictionary, recipient: Dictionary, lane: String, stamp: int) -> String:
	# A choice changed while prepare was in flight: do not send or open a late dialog.
	if stamp != generation: return "blocked"
	if not toggle.button_pressed: return "manual"
	if _binding != _current() or identity != _binding.get("identity",{}):
		disable()
		return "blocked"
	if _recipients.has(lane) and _recipients[lane] != recipient:
		disable()
		workspace.status.text = "Получатель изменился. Автосогласие остановлено; данные новому получателю не переданы."
		return "blocked"
	_recipients[lane] = recipient.duplicate(true)
	return "automatic"

func renew_mcp(identity: Dictionary, recipient: Dictionary) -> bool:
	return _recipients.has("mcp") and mode(identity,recipient,"mcp",generation) == "automatic"
