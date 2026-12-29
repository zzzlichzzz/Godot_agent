@tool
extends RefCounted

const KINDS := ["safe_rename_preview", "safe_rename_apply", "safe_node_rename_preview", "safe_node_rename_apply"]


static func received(panel, kind: String, json: Dictionary) -> void:
	match kind:
		"safe_rename_preview": _file_preview(panel, json)
		"safe_node_rename_preview": _node_preview(panel, json)
		"safe_rename_apply": _file_applied(panel, json)
		"safe_node_rename_apply": _node_applied(panel, json)


static func _file_preview(panel, json: Dictionary) -> void:
	var prep = json.get("prepared", {})
	panel._safe_rename_prepared = prep
	var ref_count := int(prep.get("reference_count", 0))
	var file_count := int(prep.get("file_count", 0))
	var aff_count := (prep.get("affected_paths", []) as Array).size()
	if panel._safe_rename_status_label:
		panel._safe_rename_status_label.text = panel._t("safe_rename_preview_found") % [ref_count, file_count, aff_count]
	var diffs = prep.get("diffs", [])
	if diffs is Array and not diffs.is_empty() and panel._view:
		var head_msg := "Предпросмотр безопасного переименования: %s -> %s" % [prep.get("old_path"), prep.get("new_path")]
		var comp_scr := str(prep.get("companion_script", ""))
		if comp_scr != "":
			head_msg += "\n(Прикреплённый скрипт сцены: %s)" % comp_scr
		panel._view.add_system(head_msg)
		for d in diffs:
			if d is Dictionary:
				panel._view.add_readonly_diff(str(d.get("path", "")), d)


static func _file_applied(panel, json: Dictionary) -> void:
	if bool(json.get("ok", false)):
		var old_p := str(json.get("old_path", ""))
		var new_p := str(json.get("new_path", ""))
		panel._sync_resource_uid(old_p, new_p)
		var ref_cnt := int(json.get("reference_count", 0))
		var file_cnt := int(json.get("file_count", 0))
		var changed_paths = json.get("changed_paths", [])
		# ЗАДАЧА 3: сервер перечислил изменённые файлы — обновляем их
		# поимённо вместо полного пересчёта проекта.
		panel._refresh_changed_paths([old_p, new_p, changed_paths])
		if changed_paths is Array:
			for cp in changed_paths:
				panel._sync_open_script_with_disk(str(cp))
				panel._auto_reload_changed_scene(str(cp))
		panel._close_ghost_script_tab(old_p)
		if FileAccess.file_exists(new_p) and new_p.ends_with(".gd"):
			var scr = ResourceLoader.load(new_p, "", ResourceLoader.CACHE_MODE_REPLACE)
			if scr is Script:
				scr.reload(true)
				EditorInterface.edit_script(scr, -1, 0, false)
		panel._remap_scenes_to_reopen(old_p, new_p)
		panel._reopen_scenes_after_write()
		var msg = panel._t("safe_rename_success") % [old_p, new_p, ref_cnt, file_cnt]
		if panel._view:
			panel._view.add_agent_message(msg, str(json.get("entry_id", "")))
		if panel._safe_rename_dialog:
			panel._safe_rename_dialog.hide()
		panel._maybe_prompt_project_reload(json)
	else:
		var err_msg = str(json.get("error", "Ошибка применения переименования"))
		if panel._safe_rename_status_label:
			panel._safe_rename_status_label.text = err_msg
		panel._log_error(err_msg)


static func _node_preview(panel, json: Dictionary) -> void:
	var prep = json.get("prepared", {})
	panel._safe_node_rename_prepared = prep
	var ref_count := int(prep.get("reference_count", 0))
	var file_count := int(prep.get("file_count", 0))
	var aff_count := (prep.get("affected_paths", []) as Array).size()
	if panel._safe_node_rename_status_label:
		panel._safe_node_rename_status_label.text = panel._t("safe_node_rename_preview_found") % [ref_count, file_count, aff_count]
	var diffs = prep.get("diffs", [])
	if diffs is Array and not diffs.is_empty() and panel._view:
		panel._view.add_system("Предпросмотр безопасного переименования узла: %s -> %s в %s" % [prep.get("node_path"), prep.get("new_name"), prep.get("scene")])
		for d in diffs:
			if d is Dictionary:
				panel._view.add_readonly_diff(str(d.get("path", "")), d)


static func _node_applied(panel, json: Dictionary) -> void:
	if bool(json.get("ok", false)):
		var scene_p := str(json.get("scene", ""))
		var old_p := str(json.get("node_path", ""))
		var new_p := str(json.get("new_name", ""))
		var ref_cnt := int(json.get("reference_count", 0))
		var file_cnt := int(json.get("file_count", 0))
		var changed_paths = json.get("changed_paths", [])
		# ЗАДАЧА 3: список изменённых файлов известен — точечное обновление.
		panel._refresh_changed_paths([scene_p, changed_paths])
		if changed_paths is Array:
			for cp in changed_paths:
				panel._sync_open_script_with_disk(str(cp))
				panel._auto_reload_changed_scene(str(cp))
		var msg = panel._t("safe_node_rename_success") % [old_p, new_p, scene_p, ref_cnt, file_cnt]
		if panel._view:
			panel._view.add_agent_message(msg, str(json.get("entry_id", "")))
		if panel._safe_node_rename_dialog:
			panel._safe_node_rename_dialog.hide()
	else:
		var err_msg = str(json.get("error", "Ошибка применения переименования узла"))
		if panel._safe_node_rename_status_label:
			panel._safe_node_rename_status_label.text = err_msg
		panel._log_error(err_msg)
	# ЗАДАЧА 3: собственное переименование завершено (успех или
	# отказ) — перехват снова активен.
	panel._node_rename_suppress = maxi(0, panel._node_rename_suppress - 1)


static func refused(panel, kind: String, response_code: int, json) -> void:
	var sr_err := str(json.get("error", "Ошибка операции переименования")) if json is Dictionary else ("Ошибка HTTP " + str(response_code))
	if kind.begins_with("safe_node_rename_"):
		if panel._safe_node_rename_status_label:
			panel._safe_node_rename_status_label.text = sr_err
		if kind == "safe_node_rename_apply":
			panel._node_rename_suppress = maxi(0, panel._node_rename_suppress - 1)
	else:
		if panel._safe_rename_status_label:
			panel._safe_rename_status_label.text = sr_err
	panel._log_error(sr_err)
