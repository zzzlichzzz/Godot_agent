extends RefCounted

static func handle_success(panel, kind: String, json, same_view := true) -> void:
	if kind == "rollback_preview":
		if bool(json.get("found", false)):
			if bool(json.get("blocked", false)):
				# Состояние файла отличается от квитанции или его не удалось проверить.
				# Откат мог бы затереть последующие правки, поэтому подтверждение не показываем.
				panel._view.add_warning(str(json.get("description", "")))
				panel._view.scroll_to_end(true)
				panel._rollback_entry_id = ""
				return
			# До всей цепочки расширяем только запрос без адреса, из меню отката последнего.
			var chain_id := str(json.get("chain_id", ""))
			var chain_total := int(json.get("chain_total", 0))
			if panel._rollback_entry_id == "" and chain_id != "" and chain_total > 1:
				panel._show_plan_rollback_dialog(chain_id, panel._t("plan_rb_step_desc") % [chain_total, chain_total])
			else:
				panel._show_rollback_dialog(str(json.get("description", "")))
		else:
			panel._view.add_system(panel._t("rb_gone") if bool(json.get("gone", false)) else panel._t("rb_nothing"))
			panel._view.scroll_to_end(true)
			panel._rollback_entry_id = ""
		return

	if kind in ["rollback", "plan_rollback_chain"]:
		if same_view:
			var message := str(json.get("message", panel._t("rollback_done")))
			panel._view.add_success(panel._t("success_prefix") + message)
			panel._note_autoload_removed(json)
			if bool(json.get("requires_editor_restart", false)):
				panel._view.add_warning("Перезапустите редактор Godot, чтобы восстановленные настройки проекта полностью применились.")
		# Обновляем открытые вкладки с диска и закрываем вкладки удалённых файлов.
		var paths = json.get("paths")
		if paths is Array:
			for path in paths:
				if FileAccess.file_exists(str(path)):
					panel._sync_open_script_with_disk(str(path))
					panel._auto_reload_changed_scene(str(path))
				else:
					panel._close_ghost_script_tab(str(path))
		var changed_path = json.get("changed_path")
		var changed_block = json.get("changed_block")
		if kind == "rollback" and changed_path != null and changed_block != null and str(changed_block) != "":
			if panel._hl: panel._hl.apply(str(changed_path), str(changed_block))
		else:
			if panel._hl: panel._hl.clear()
		if not same_view: return
		panel._maybe_prompt_project_reload(json)
		await panel.get_tree().process_frame
		panel._scroll_chat_to_end()

static func handle_error(panel, kind: String, json, response_code: int, error_message: String) -> void:
	if json != null and json.get("needs_force") == true:
		if kind == "plan_rollback_chain":
			panel._plan_rollback_force_next = true
			panel._view.add_warning(panel._t("plan_rb_needs_force"))
			panel._show_plan_rollback_dialog(panel._plan_rollback_chain_id, panel._t("plan_rb_force_desc"))
			await panel.get_tree().process_frame
			panel._scroll_chat_to_end()
			return
		panel._rollback_force_next = true
		# Force остаётся привязан к записи, для которой пользователь увидел конфликт.
		panel._rollback_force_entry_id = panel._rollback_entry_id
	panel._log_error((panel._t("srv_error") % str(response_code)) + error_message)