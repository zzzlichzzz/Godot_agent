@tool
extends RefCounted

const FINALIZE := ["scene_finalize", "project_settings_finalize", "resource_finalize"]
const TERMINAL_CODES := [400, 403, 409, 410, 413]


static func execute(panel, json: Dictionary) -> bool:
	if bool(json.get("execute_in_editor", false)):
		var editor_action_kind := str(json.get("editor_action_kind", "scene"))
		if editor_action_kind == "project_settings":
			panel._execute_project_settings_action(json)
		elif editor_action_kind == "resource":
			panel._execute_resource_action(json)
		elif editor_action_kind == "scene":
			panel._execute_scene_action(json)
		else:
			panel._log_error("Неизвестный тип editor-транзакции: " + editor_action_kind)
		return true

	if json.get("runtime_request") is Dictionary:
		panel._start_runtime_inspect(json)
		return true

	if json.get("runtime_check_request") is Dictionary:
		panel._start_runtime_check(json)
		return true
	return false


static func sync_receipt(panel, json: Dictionary, same_view: bool) -> void:
	var changed_paths = json.get("changed_paths")
	if changed_paths is Array:
		for changed_path in changed_paths:
			panel._sync_open_script_with_disk(str(changed_path))
			panel._auto_reload_changed_scene(str(changed_path))
	else:
		panel._force_reload_open_script()
	if panel._last_pending_action_path != "":
		panel._auto_reload_changed_scene(panel._last_pending_action_path)
	if panel._last_pending_action_dest != "":
		panel._auto_reload_changed_scene(panel._last_pending_action_dest)
	panel._reopen_scenes_after_write()  # v49: вернуть сцены, закрытые перед записью, — уже в новом виде
	if not same_view and panel._pending_action_active: return
	panel._last_pending_action_type = ""
	panel._last_pending_action_path = ""
	panel._last_pending_action_dest = ""
	panel._last_pending_action_paths = PackedStringArray()
	# A receipt can outlive its transcript. Never start a follow-up in the new view.
	if not same_view: return
	# Открываем изменённый файл и подсвечиваем строки, написанные агентом.
	var ch_path = json.get("changed_path")
	var ch_block = json.get("changed_block")
	if ch_path != null and ch_block != null and str(ch_block) != "":
		if panel._hl: panel._hl.apply(str(ch_path), str(ch_block))


static func finalized(panel, kind: String, json: Dictionary) -> void:
	if kind == "resource_finalize":
		var resource_path = str(panel._pending_resource_action.get("resource", ""))
		if bool(json.get("success", false)):
			panel._view.add_agent_message(str(json.get("answer", "Структурные изменения ресурса применены.")),
				str(json.get("history_entry_id", "")))
		elif bool(json.get("restored", false)):
			panel._view.add_warning(str(json.get("answer", "Исходный ресурс восстановлен.")))
			if panel._resource_executor:
				panel._resource_executor.reload_after_recovery(resource_path)
		else:
			panel._view.add_error(str(json.get("answer", "Не удалось безопасно завершить транзакцию ресурса.")))
	elif kind == "project_settings_finalize":
		if bool(json.get("success", false)):
			panel._view.add_agent_message(str(json.get("answer", "Настройки проекта применены.")),
				str(json.get("history_entry_id", "")))
			panel._view.add_warning("Перезапустите редактор Godot, чтобы все настройки и autoload гарантированно обновились.")
		elif bool(json.get("restored", false)):
			panel._view.add_warning(str(json.get("answer", "Исходный project.godot восстановлен. Перезапустите редактор.")))
		else:
			panel._view.add_error(str(json.get("answer", "Не удалось безопасно завершить транзакцию настроек.")))
	elif kind == "scene_finalize":
		var scene_path = str(panel._pending_scene_action.get("scene", ""))
		if bool(json.get("success", false)):
			panel._view.add_agent_message(str(json.get("answer", "Структурные изменения сцены применены.")),
				str(json.get("history_entry_id", "")))
		elif bool(json.get("restored", false)):
			panel._view.add_warning(str(json.get("answer", "Исходная сцена восстановлена.")))
			if panel._scene_executor:
				panel._scene_executor.reload_after_recovery(scene_path)
		else:
			panel._view.add_error(str(json.get("answer", "Не удалось безопасно завершить транзакцию сцены.")))
	_clear(panel, kind.trim_suffix("_finalize"))


static func refused(panel, kind: String, response_code: int, json) -> void:
	var finalize_kind = kind.trim_suffix("_finalize")
	if not (response_code in TERMINAL_CODES):
		panel._schedule_finalize_retry(finalize_kind)
		return
	var fallback := "Сервер отклонил завершение транзакции."
	if json:
		fallback = str(json.get("answer", json.get("error", fallback)))
	panel._view.add_error(fallback)
	_clear(panel, finalize_kind)


static func _clear(panel, finalize_kind: String) -> void:
	match finalize_kind:
		"scene":
			panel._pending_scene_action = {}
			panel._pending_scene_expected_hash = ""
			panel._pending_scene_semantic_hash = ""
		"project_settings":
			panel._pending_project_settings_action = {}
			panel._pending_project_settings_expected_hash = ""
			panel._pending_project_settings_semantic_hash = ""
		"resource":
			panel._pending_resource_action = {}
			panel._pending_resource_expected_hash = ""
			panel._pending_resource_semantic_hash = ""
			panel._pending_resource_dependency_fingerprint = ""
	panel._discard_pending_finalize(finalize_kind)
	panel._last_pending_action_type = ""
	panel._last_pending_action_paths = PackedStringArray()
