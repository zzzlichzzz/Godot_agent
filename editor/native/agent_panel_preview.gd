@tool
extends RefCounted

static func offer(panel, pending: Dictionary, json: Dictionary) -> bool:
	var identity = json.get("preview", {})
	if identity is Dictionary and identity.has("digest"):
		panel.set_meta("confirm_identity", {"plan_id": identity.plan_id, "digest": identity.digest, "chat_id": panel._current_chat_id})
	var description = json.get("pending_action_description", panel._t("agent_wants_action"))
	if description == null: description = panel._t("agent_wants_action")
	panel._last_pending_action_type = str(pending.get("action", ""))
	panel._last_pending_action_path = str(pending.get("path", ""))
	if panel._last_pending_action_path.is_empty():
		panel._last_pending_action_path = str(pending.get("scene", ""))
	panel._last_pending_action_dest = str(pending.get("dest", ""))
	# Список мест с галочками (Этап 4.3): показываем в карточке ДО
	# подтверждения, чтобы снятые места были видны пользователю.
	panel._pending_rename_usages = []
	var raw_usages = json.get("pending_action_usages", json.get("suggested_usages", []))
	if raw_usages is Array:
		panel._pending_rename_usages = raw_usages
	panel._last_pending_action_paths = PackedStringArray()
	var raw_paths = pending.get("paths", [])
	if raw_paths is Array and not raw_paths.is_empty():
		for raw_path in raw_paths:
			panel._last_pending_action_paths.append(str(raw_path))
	elif pending.has("affected_paths"):
		for raw_path in pending.get("affected_paths", []):
			panel._last_pending_action_paths.append(str(raw_path))
	panel._set_pending_action(true, str(description))
	panel._guard_confirm_buttons()
	if not _prepare(panel, pending, json): return false
	_show_card(panel, str(description), json)
	return true


static func _prepare(panel, pending: Dictionary, json: Dictionary) -> bool:
	if panel._last_pending_action_type in ["edit_scene", "create_scene"]:
		var scene_preview = panel._prepare_scene_action(pending, json.get("scene_prepare", {}))
		if not bool(scene_preview.get("ok", false)):
			panel._view.add_warning("Godot отклонил предпросмотр сцены: " + str(scene_preview.get("error", "")))
			panel._on_reject_pressed()
			return false
		var preview_lines = scene_preview.get("changes", [])
		if preview_lines is Array and not preview_lines.is_empty():
			panel._view.add_system("Предпросмотр структурных изменений:\n• " + "\n• ".join(preview_lines))
	elif panel._last_pending_action_type == "edit_project_settings":
		var settings_preview = panel._prepare_project_settings_action(
			pending, json.get("project_settings_prepare", {}))
		if not bool(settings_preview.get("ok", false)):
			panel._view.add_warning("Godot отклонил настройки проекта: " + str(settings_preview.get("error", "")))
			panel._on_reject_pressed()
			return false
		var settings_lines = settings_preview.get("changes", [])
		if settings_lines is Array and not settings_lines.is_empty():
			panel._view.add_system("Предпросмотр настроек проекта:\n• " + "\n• ".join(settings_lines))
	elif panel._last_pending_action_type == "edit_resource":
		var resource_preview = panel._prepare_resource_action(
			pending, json.get("resource_prepare", {}))
		if not bool(resource_preview.get("ok", false)):
			panel._view.add_warning("Godot отклонил ресурс: " + str(resource_preview.get("error", "")))
			panel._on_reject_pressed()
			return false
		var resource_lines = resource_preview.get("changes", [])
		if resource_lines is Array and not resource_lines.is_empty():
			panel._view.add_system("Предпросмотр структурных изменений ресурса:\n• " +
				"\n• ".join(resource_lines))
	return true


static func _show_card(panel, description: String, json: Dictionary) -> void:
	var pcode = json.get("pending_action_code")
	var pdiff = json.get("pending_action_diff")
	var pdiffs = json.get("pending_action_diffs")
	var diff_data: Dictionary = pdiff if pdiff is Dictionary else {}
	# Дифф сам по себе достаточен для карточки: patch_file, который
	# только УДАЛЯЕТ код, приходит с пустым replace — раньше такой
	# правке доставалась безликая карточка подтверждения.
	if pdiffs is Array and not (pdiffs as Array).is_empty():
		for raw_diff in pdiffs:
			if raw_diff is Dictionary:
				var readonly_diff := raw_diff as Dictionary
				panel._view.add_readonly_diff(str(readonly_diff.get("path", "")), readonly_diff)
	elif (pcode != null and str(pcode) != "") or not diff_data.is_empty():
		var file_path = panel._last_pending_action_path if panel._last_pending_action_path != "" else panel._last_pending_action_dest
		var card = panel._view.add_diff_preview(file_path, str(pcode) if pcode != null else "", diff_data)
		if card:
			card.diff_applied.connect(func(_p): panel._on_confirm_pressed())
			card.diff_rejected.connect(func(_p): panel._on_reject_pressed())
		return
	var confirmation: PanelContainer = panel._view.add_confirmation_card(
		str(description),
		func(): panel._on_confirm_pressed(),
		func(): panel._on_reject_pressed()
	)
	panel._attach_rename_usage_checklist(confirmation)
