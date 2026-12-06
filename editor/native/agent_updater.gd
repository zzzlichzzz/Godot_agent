@tool
extends "agent_release_notes.gd"
## UI/transport only. Installation policy lives in deployment.updates (ADR-0104).

signal update_available(info: Dictionary)
signal update_progress(phase: String, current: int, total: int)
signal update_completed(restart_needed: bool)
signal update_error(message: String)
signal check_completed(has_update: bool, info: Dictionary)

const CACHE_FILE := "user://godot_agent_update_check.json"
const CACHE_TTL_SECONDS := 86400
const ThemeStyle = preload("agent_theme.gd")
var server_shutdown_url := ""
var server_pid_file := ""  # Compatibility: never kill a process from an unverified PID file.
var _latest_release_info: Dictionary = {}
var _pid := -1
var _phase := ""
var _job := ""
var _helper := ""
var _addon := ""
var _force := false
var _confirmation: ConfirmationDialog
var _launcher: Node


func get_addon_root() -> String:
	return get_script().resource_path.get_base_dir().get_base_dir().get_base_dir()


func get_current_version() -> String:
	var config := ConfigFile.new()
	if config.load(get_addon_root().path_join("plugin.cfg")) == OK:
		return str(config.get_value("plugin", "version", "unknown"))
	return "unknown"


func check_for_updates(force: bool = false) -> void:
	if _pid > 0 or is_instance_valid(_launcher):
		return
	_force = force
	if not force and FileAccess.file_exists(CACHE_FILE):
		var cached = JSON.parse_string(FileAccess.get_file_as_string(CACHE_FILE))
		if cached is Dictionary and cached.get("current_version", "") == get_current_version():
			var age := int(Time.get_unix_time_from_system()) - int(cached.get("checked_at", 0))
			if age >= 0 and age < CACHE_TTL_SECONDS:
				_publish(cached)
				return
	_launch("check", true)


func is_manual_check() -> bool:
	return _force


func _publish(info: Dictionary) -> void:
	_latest_release_info = info
	info["notes"] = markdown_to_bbcode(str(info.get("body", "")))
	var has_update: bool = info.get("has_update", false)
	if has_update:
		update_available.emit(info)
	check_completed.emit(has_update, info)


func start_update(_target_download_url: String = "") -> void:
	# Never accept an arbitrary URL from UI/cache. Helper selects the fixed-origin asset.
	if _pid <= 0 and not is_instance_valid(_launcher):
		_launch("prepare", true)


func _launch(operation: String, fresh: bool) -> void:
	if is_instance_valid(_launcher):
		return
	_addon = ProjectSettings.globalize_path(get_addon_root())
	var filename := "godot_agent_server.exe" if OS.get_name() == "Windows" else "godot_agent_server"
	if fresh:
		var source := _addon.path_join("python/dist/" + filename)
		if not FileAccess.file_exists(source):
			update_error.emit("Нет bundled updater для этой платформы. Установите полный platform release.")
			return
		_job = ProjectSettings.globalize_path("user://agent-updates/job-%s-%s" % [Time.get_ticks_usec(), OS.get_process_id()])
		_helper = _job.path_join(filename)
	var args := PackedStringArray(["--agent-update", operation, "--addon", _addon, "--job", _job])
	if operation == "apply":
		args.append_array(["--approved", "--digest", str(_latest_release_info.get("digest", "")), "--parent", str(OS.get_process_id())])
	_phase = operation
	_launcher = load(get_script().resource_path.get_base_dir().path_join("agent_update_launch.gd")).new()
	get_tree().root.add_child(_launcher)
	_launcher.completed.connect(_on_launch_completed)
	update_progress.emit("downloading" if operation == "prepare" else "checking", 0, 100)
	_launcher.start(_addon.path_join("python/dist/" + filename), _helper, _job, args, fresh, operation != "apply")


func _on_launch_completed(result: Dictionary) -> void:
	_launcher = null
	if result.get("cancelled", false):
		return
	if result.has("error"):
		update_error.emit(str(result["error"]))
		check_completed.emit(false, {})
		return
	_pid = int(result.get("pid", -1))
	set_process(true)


func _process(_delta: float) -> void:
	if _pid <= 0 or OS.is_process_running(_pid):
		return
	_pid = -1
	set_process(false)
	var response = JSON.parse_string(FileAccess.get_file_as_string(_job.path_join("result.json")))
	if not response is Dictionary or not response.get("ok", false):
		if _force or _phase != "check":
			update_error.emit(str(response.get("error", "Update helper завершился без результата")) if response is Dictionary else "Некорректный результат update helper")
		check_completed.emit(false, {})
		return
	if _phase == "check":
		response["checked_at"] = int(Time.get_unix_time_from_system())
		var cache := FileAccess.open(CACHE_FILE, FileAccess.WRITE)
		if cache:
			cache.store_string(JSON.stringify(response))
		_publish(response)
	elif _phase == "prepare":
		_latest_release_info = response
		_confirm_plan(response)
	elif _phase == "apply":
		update_completed.emit(true)


func _confirm_plan(info: Dictionary) -> void:
	_confirmation = ConfirmationDialog.new()
	_confirmation.title = "Подтверждение обновления Godot Agent"
	var rows: Array = info.get("plan", {}).get("files", [])
	var names := PackedStringArray()
	for row in rows.slice(0, 15):
		names.append(str(row.get("path", "")))
	_confirmation.dialog_text = "Версия %s → %s. Проверены SHA256 и %d файлов.\n%s\n\nПлан: %s\nПосле подтверждения сохраните проект, закройте MCP-клиент и этот редактор обычным способом. Обновление применится после закрытия. Затем откройте проект заново. Пользовательские файлы сохраняются.\nСостояние и резервная копия: %s" % [get_current_version(), info.get("version", ""), rows.size(), "\n".join(names), info.get("digest", ""), _job]
	_confirmation.ok_button_text = "Подтвердить установку после закрытия"
	_confirmation.confirmed.connect(_schedule_install)
	_confirmation.canceled.connect(func():
		_confirmation.queue_free()
		update_error.emit("Обновление отменено: файлы аддона не изменены"))
	add_child(_confirmation)
	ThemeStyle.style_dialog(_confirmation)
	_confirmation.popup_centered(Vector2i(ThemeStyle.px(760), ThemeStyle.px(520)))


func _schedule_install() -> void:
	_confirmation.queue_free()
	shutdown_server()
	_launch("apply", false)
	# Do NOT claim completion: the helper is still waiting for this editor to exit.
	update_progress.emit("waiting_for_editor", 0, 100)
	var notice := AcceptDialog.new()
	notice.dialog_text = "Установка запланирована. Сохраните проект, закройте MCP и редактор. При ошибке helper сохранит журнал/резервную копию; результат: " + _job.path_join("result.json")
	add_child(notice)
	ThemeStyle.style_dialog(notice)
	notice.popup_centered(Vector2i(ThemeStyle.px(720), ThemeStyle.px(220)))


func cancel_update() -> void:
	# No writes are applied before confirmation; do not kill an applying helper.
	if is_instance_valid(_launcher):
		_launcher.cancel()
	if _pid > 0 and _phase in ["check", "prepare"]:
		OS.kill(_pid)
		_pid = -1
		set_process(false)


func _exit_tree() -> void:
	cancel_update()


func verify_and_install_zip(_zip_path: String) -> Dictionary:
	return {"ok": false, "error": "Raw ZIP install disabled: use verified release → plan → approval"}


func shutdown_server() -> void:
	if server_shutdown_url != "":
		var http := HTTPRequest.new()
		add_child(http)
		var token := FileAccess.get_file_as_string("user://godot_agent_token.txt").strip_edges()
		http.request(server_shutdown_url, ["Content-Type: application/json", "X-Agent-Token: " + token], HTTPClient.METHOD_POST, "{}")
		get_tree().create_timer(3.0).timeout.connect(http.queue_free)


func restart_editor() -> void:
	# A pending install must finish before a new editor loads addon scripts.
	if _phase == "apply":
		update_error.emit("Сначала закройте редактор и дождитесь result.json; затем откройте проект")
	elif Engine.is_editor_hint():
		EditorInterface.restart_editor(true)


func open_github_release(_url: String = "") -> void:
	OS.shell_open("https://github.com/zzzlichzzz/Godot_agent/releases/latest")
