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
var _progress_elapsed := 0.0
var _last_progress := ""
var _scheduling := false


func get_addon_root() -> String:
	return get_script().resource_path.get_base_dir().get_base_dir().get_base_dir()


func get_current_version() -> String:
	var config := ConfigFile.new()
	if config.load(get_addon_root().path_join("plugin.cfg")) == OK:
		return str(config.get_value("plugin", "version", "unknown"))
	return "unknown"


func check_for_updates(force: bool = false) -> void:
	if _pid > 0 or is_instance_valid(_launcher) or _scheduling or is_instance_valid(_confirmation):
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
	if _pid <= 0 and not is_instance_valid(_launcher) and not _scheduling and not is_instance_valid(_confirmation):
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
	_last_progress = ""
	_launcher = load(get_script().resource_path.get_base_dir().path_join("agent_update_launch.gd")).new()
	get_tree().root.add_child(_launcher)
	_launcher.completed.connect(_on_launch_completed)
	update_progress.emit("preparing_helper", 0, 0)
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


func _process(delta: float) -> void:
	if _pid <= 0:
		return
	_progress_elapsed += delta
	if _progress_elapsed >= 0.2:
		_progress_elapsed = 0.0
		_read_progress()
	if OS.is_process_running(_pid):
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
		update_progress.emit("awaiting_confirmation", 0, 0)
		_confirm_plan(response)
	elif _phase == "apply":
		update_completed.emit(true)


func _read_progress() -> void:
	var path := _job.path_join("progress.json")
	if not FileAccess.file_exists(path):
		return  # Older trusted helpers do not publish byte progress.
	var file := FileAccess.open(path, FileAccess.READ)
	if not file or file.get_length() > 4096:
		return
	var text := file.get_as_text()
	if text == _last_progress:
		return
	var info = JSON.parse_string(text)
	if not info is Dictionary or info.get("schema", 0) != 1 or info.get("operation", "") != _phase:
		return
	if typeof(info.get("current", 0)) not in [TYPE_INT, TYPE_FLOAT] or typeof(info.get("total", 0)) not in [TYPE_INT, TYPE_FLOAT]:
		return
	var phase := str(info.get("phase", ""))
	if phase not in ["checking_release", "connecting", "downloading", "verifying", "awaiting_confirmation", "waiting_for_editor", "waiting_for_runtime", "installing", "rolling_back", "completed", "failed"]:
		return
	var current := clampi(int(info.get("current", 0)), 0, 400000000)
	var total := clampi(int(info.get("total", 0)), 0, 400000000)
	_last_progress = text
	update_progress.emit(phase, current, total)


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
	if _scheduling:
		return
	_confirmation.queue_free()
	_scheduling = true
	update_progress.emit("stopping_server", 0, 0)
	if not await shutdown_server():
		_scheduling = false
		return
	_launch("apply", false)
	_scheduling = false
	# Do NOT claim completion: the helper is still waiting for this editor to exit.
	update_progress.emit("waiting_for_editor", 0, 0)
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


func shutdown_server() -> bool:
	if server_shutdown_url == "":
		return true
	var http := HTTPRequest.new()
	http.timeout = 5.0
	http.body_size_limit = 4096
	add_child(http)
	var token := FileAccess.get_file_as_string("user://godot_agent_token.txt").strip_edges()
	var body := JSON.stringify({"project_root": ProjectSettings.globalize_path("res://"), "user_data_dir": OS.get_user_data_dir()})
	var error := http.request(server_shutdown_url, ["Content-Type: application/json", "X-Agent-Token: " + token], HTTPClient.METHOD_POST, body)
	if error != OK:
		http.queue_free()
		update_error.emit("Не удалось запросить остановку сервера; установка не запущена. Закройте сервер/MCP и повторите.")
		return false
	var result: Array = await http.request_completed
	http.queue_free()
	if result[0] == HTTPRequest.RESULT_CANT_CONNECT:
		return true  # No HTTP listener; helper still verifies the runtime lease/executable.
	var parsed := JSON.new()
	var valid: bool = result[0] == HTTPRequest.RESULT_SUCCESS and result[1] == 200
	valid = valid and parsed.parse((result[3] as PackedByteArray).get_string_from_utf8()) == OK
	var response = parsed.data
	if not valid or not response is Dictionary or response.get("ok", false) != true:
		update_error.emit("Сервер не подтвердил остановку; установка не запущена. Закройте сервер/MCP и повторите.")
		return false
	return true  # Acknowledgement only: helper waits for the actual runtime lease to close.


func restart_editor() -> void:
	# A pending install must finish before a new editor loads addon scripts.
	if _phase == "apply":
		update_error.emit("Сначала закройте редактор и дождитесь result.json; затем откройте проект")
	elif Engine.is_editor_hint():
		EditorInterface.restart_editor(true)


func open_github_release(_url: String = "") -> void:
	OS.shell_open("https://github.com/zzzlichzzz/Godot_agent/releases/latest")
