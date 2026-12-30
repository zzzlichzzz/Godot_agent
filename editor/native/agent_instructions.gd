@tool
extends Node
## Only the installed helper reads or writes project rules.

var _english := false
var _closing := false
var _dialog: AcceptDialog
var _thread: Thread
var _request := ""
var _operation := ""
var _deadline := 0
var _next_read := 0
var _pid := 0


func _ready() -> void:
	set_process(false)


func _t(ru: String, en: String) -> String:
	return en if _english else ru


func open(automatic: bool, english: bool) -> void:
	if _closing:
		return
	_english = english
	if is_instance_valid(_dialog) and _dialog.visible:
		if not automatic:
			_dialog.grab_focus()
		return
	if not _operation.is_empty():
		return
	if automatic and _seen_current_version():
		return
	_start("offer" if automatic else "preview", {})


func _seen_current_version() -> bool:
	var project := ProjectSettings.globalize_path("res://").trim_suffix("/")
	var marker := "user://rebuild_state/cli/instructions/" + project.sha256_text() + "/seen"
	if not FileAccess.file_exists(marker):
		return false
	var seen := FileAccess.open(marker, FileAccess.READ)
	if seen == null or seen.get_length() != 65:
		return false
	# Fast path only. The helper owns the text and checks the version again.
	var addon := (get_script() as Script).resource_path.get_base_dir().get_base_dir().get_base_dir()
	var guide := FileAccess.open(addon.path_join("contract/mcp_instructions.md"), FileAccess.READ)
	if guide == null or guide.get_length() == 0 or guide.get_length() > 8192:
		return false
	return seen.get_as_text() == guide.get_as_text().sha256_text() + "\n"


func close() -> void:
	_closing = true
	_dispose_dialog()
	if _operation.is_empty():
		queue_free()


func _dispose_dialog() -> void:
	if is_instance_valid(_dialog):
		_dialog.hide()
		_dialog.queue_free()
	_dialog = null


func _reply_path() -> String:
	return "user://godot_agent_instructions_" + _request + ".json"


func _installed() -> String:
	if OS.get_name() not in ["Windows", "Linux"]:
		return ""
	var script := get_script() as Script
	var addon := script.resource_path.get_base_dir().get_base_dir().get_base_dir()
	if addon.get_base_dir() != "res://addons":
		return ""
	var path := addon.path_join("python/dist/godot_agent_server")
	if OS.get_name() == "Windows":
		path += ".exe"
	var folder := DirAccess.open("res://")
	if folder == null or not FileAccess.file_exists(path):
		return ""
	for part in ["res://addons", addon, addon.path_join("python"), path.get_base_dir(), path]:
		if folder.is_link(part):
			return ""
	return ProjectSettings.globalize_path(path)


func _start(operation: String, plan: Dictionary) -> void:
	if _closing or not _operation.is_empty() or operation not in ["offer", "preview", "decline", "apply", "rollback"]:
		return
	_dispose_dialog()
	_operation = operation
	var executable := _installed()
	var project := ProjectSettings.globalize_path("res://").trim_suffix("/")
	var profile := OS.get_user_data_dir()
	_request = Crypto.new().generate_random_bytes(16).hex_encode()
	if executable.is_empty() or _request.length() != 32 or profile == project or profile.begins_with(project + "/"):
		_finish({})
		return
	var args := PackedStringArray(["--agent-instructions", operation, "--project", project,
		"--state", profile, "--godot-bin", OS.get_executable_path(), "--request", _request])
	if operation in ["decline", "apply", "rollback"]:
		if not _valid_plan(plan):
			_finish({})
			return
		args.append_array(PackedStringArray(["--plan-id", plan.plan_id, "--digest", plan.digest]))
		if operation in ["apply", "rollback"]:
			args.append("--approved")
	_deadline = Time.get_ticks_msec() + 60000
	_next_read = 0
	_thread = Thread.new()
	if _thread.start(_launch.bind(executable, args)) != OK:
		_thread = null
		_finish({})
		return
	set_process(true)


func _launch(executable: String, args: PackedStringArray) -> int:
	return OS.create_process(executable, args, false)


func _process(_delta: float) -> void:
	if _thread != null:
		if _thread.is_alive():
			return
		_pid = _thread.wait_to_finish()
		_thread = null
	var now := Time.get_ticks_msec()
	if now < _next_read:
		return
	_next_read = now + 125
	var path := _reply_path()
	if not FileAccess.file_exists(path):
		if _pid <= 0 or now >= _deadline or not OS.is_process_running(_pid):
			_finish({})
		return
	var output := FileAccess.open(path, FileAccess.READ)
	if output == null:
		if now >= _deadline:
			_finish({})
		return
	var result: Variant = null
	if output.get_length() <= 8192:
		result = JSON.parse_string(output.get_as_text())
	output.close()
	if result is Dictionary and result.get("request") == _request:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
		_finish(result)
	else:
		_finish({})


func _exit_tree() -> void:
	if _thread != null:
		_thread.wait_to_finish()
		_thread = null


func _valid_plan(plan: Dictionary) -> bool:
	var key := str(plan.get("plan_id", ""))
	var digest := str(plan.get("digest", ""))
	return key.length() == 17 and key.begins_with("plan_") and key.substr(5).is_valid_hex_number(false) \
		and digest.length() == 64 and digest.is_valid_hex_number(false) and plan.get("create") is bool


func _finish(result: Dictionary) -> void:
	set_process(false)
	var operation := _operation
	_operation = ""
	if _closing:
		queue_free()
		return
	var state := str(result.get("state", "ERROR"))
	if operation == "offer" and state != "PREPARED":
		if state == "ERROR":
			push_warning(_t("Godot Agent: проверьте AGENTS.md через меню «Инструкции MCP».",
				"Godot Agent: check AGENTS.md in the MCP instructions menu."))
		return
	if operation in ["preview", "offer"]:
		if state == "PREPARED" and _valid_plan(result) and result.get("addition") is String \
				and result.get("previous") is String and result.get("claude") is bool:
			_confirm(result, false)
			return
		if state == "INSTALLED" and _valid_plan(result):
			_confirm(result, true)
			return
		if state in ["CUSTOM", "INSTALLED"]:
			_message(_t("В AGENTS.md уже есть инструкции. Файл сохранён без изменений.",
				"AGENTS.md already contains instructions. The file was left unchanged."))
			return
	if operation == "decline" and state == "REJECTED":
		return
	if operation == "apply" and state == "COMMITTED":
		_message(_t("Инструкции сохранены в AGENTS.md. Откройте новый чат с подключённым MCP. Для отката откройте этот пункт меню ещё раз.",
			"Instructions saved in AGENTS.md. Start a new chat with MCP connected. Reopen this menu to undo."))
		return
	if operation == "rollback" and state == "ROLLED_BACK":
		_message(_t("Изменение AGENTS.md отменено.", "The AGENTS.md change was undone."))
		return
	var kind := str(result.get("kind", "unavailable"))
	if kind in ["conflict", "stale_plan", "expired"]:
		_message(_t("Файл или план изменился, либо проект занят. Снова откройте предпросмотр.",
			"The file or plan changed, or the project is busy. Reopen the preview."))
	elif kind in ["invalid_input", "denied"]:
		_message(_t("Проверьте AGENTS.md: нужен обычный файл UTF-8 без ссылок и повреждённых маркеров.",
			"Check AGENTS.md: use a regular UTF-8 file without links or damaged markers."))
	else:
		_message(_t("Операция не подтверждена. Проверьте AGENTS.md и установленный сервер в python/dist.",
			"Operation unconfirmed. Check AGENTS.md and the installed server in python/dist."))


func _message(text: String) -> void:
	_dispose_dialog()
	_dialog = AcceptDialog.new()
	_dialog.title = "Godot Agent · AGENTS.md"
	_dialog.exclusive = false
	_dialog.dialog_autowrap = true
	_dialog.dialog_text = text
	add_child(_dialog)
	_dialog.popup_centered_clamped(Vector2i(540, 180))


func _preview_text(text: String) -> TextEdit:
	var preview := TextEdit.new()
	preview.editable = false
	preview.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	preview.text = text
	preview.custom_minimum_size = Vector2(0, 132)
	return preview


func _confirm(plan: Dictionary, undo: bool) -> void:
	var dialog := ConfirmationDialog.new()
	_dialog = dialog
	dialog.title = _t("Godot Agent · Инструкции MCP", "Godot Agent · MCP instructions")
	dialog.exclusive = false
	dialog.dialog_autowrap = true
	dialog.cancel_button_text = _t("Отмена", "Cancel") if undo else _t("Не добавлять", "Don't add")
	if undo:
		dialog.dialog_text = _t("Удалить созданный плагином AGENTS.md?", "Delete the AGENTS.md created by the plugin?") if plan.create else _t(
			"Убрать блок Godot Agent и вернуть AGENTS.md к состоянию до добавления?",
			"Remove the Godot Agent block and restore the previous AGENTS.md?")
		if plan.get("update", false):
			dialog.dialog_text = _t("Вернуть предыдущий текст инструкций в AGENTS.md?", "Restore the previous instructions in AGENTS.md?")
		dialog.ok_button_text = _t("Откатить", "Undo")
	else:
		var scroll := ScrollContainer.new()
		scroll.custom_minimum_size = Vector2(0, 190)
		scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
		scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		dialog.add_child(scroll)
		var column := VBoxContainer.new()
		column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		scroll.add_child(column)
		var description := Label.new()
		description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		column.add_child(description)
		description.text = _t("Создать AGENTS.md рядом с project.godot?", "Create AGENTS.md next to project.godot?") if plan.create else _t(
			"Дополнить AGENTS.md в конце, сохранив ваши правила?", "Append to AGENTS.md, preserving your rules?")
		var previous := str(plan.get("previous", ""))
		if not previous.is_empty():
			description.text = _t("Обновить раздел Godot Agent MCP в AGENTS.md? Остальные правила сохранятся.",
				"Update the Godot Agent MCP section in AGENTS.md? Your other rules will stay unchanged.")
		description.text += _t(" Новые чаты смогут прочитать приоритет инструментов Godot Agent. MCP нужно подключить отдельно.",
			" New chats can read which Godot Agent tools to use first. Connect MCP separately.")
		if plan.claude:
			description.text += _t("\nВажно: OpenCode перестанет автоматически читать соседний CLAUDE.md. Его текст не переносится.",
				"\nImportant: OpenCode will stop automatically loading the adjacent CLAUDE.md. Its contents won't be copied.")
		if previous.is_empty():
			dialog.ok_button_text = _t("Создать", "Create") if plan.create else _t("Добавить", "Append")
			column.add_child(_preview_text(plan.addition))
		else:
			dialog.ok_button_text = _t("Обновить", "Update")
			dialog.cancel_button_text = _t("Оставить как есть", "Keep current")
			var tabs := TabContainer.new()
			column.add_child(tabs)
			tabs.add_child(_preview_text(plan.addition))
			tabs.add_child(_preview_text(previous))
			tabs.set_tab_title(0, _t("Новый текст", "Proposed"))
			tabs.set_tab_title(1, _t("Сейчас", "Current"))
		dialog.canceled.connect(_start.bind("decline", plan), CONNECT_ONE_SHOT)
	dialog.confirmed.connect(_start.bind("rollback" if undo else "apply", plan), CONNECT_ONE_SHOT)
	add_child(dialog)
	dialog.popup_centered_clamped(Vector2i(520, 180) if undo else Vector2i(680, 360))
	dialog.get_cancel_button().grab_focus()
