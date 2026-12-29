@tool
extends RefCounted

static func started(panel, json: Dictionary, same_view: bool) -> void:
	panel._reopen_scenes_after_write()
	if not same_view: return
	panel._last_pending_action_type = ""
	panel._last_pending_action_path = ""
	panel._last_pending_action_dest = ""
	var has_answer_plan: bool = json.has("answer") and json["answer"] != null and str(json["answer"]) != ""
	if has_answer_plan:
		panel._view.add_agent_message(str(json["answer"]))
	panel._start_plan_execution(int(json.get("plan_total", 0)))
	await _scroll_if_current(panel)


static func step(panel, json: Dictionary, same_view: bool) -> void:
	# Даже после перехода в другой чат шаг мог изменить файлы на диске.
	if not same_view or not panel._plan_active:
		_sync_step(panel, json)
		panel._end_plan_execution()
		return
	var p_index := int(json.get("index", 0))
	var p_total = int(json.get("total", panel._plan_total))
	var p_chain = str(json.get("chain_id", panel._plan_chain_id))
	panel._plan_chain_id = p_chain
	panel._plan_index = p_index
	var p_msg := str(json.get("message", ""))
	var p_ok := bool(json.get("ok", false))
	var p_done := bool(json.get("done", false))
	var p_stopped := bool(json.get("stopped", false))
	if p_index >= 0 and is_instance_valid(panel._active_plan_card) and panel._active_plan_card.steps_container.get_child_count() > p_index:
		var step_item = panel._active_plan_card.steps_container.get_child(p_index) as PlanStepItem
		if step_item:
			step_item.description_label.text = p_msg
		if p_done:
			panel._active_plan_card.update_step(p_index, "done")
		elif p_ok:
			panel._active_plan_card.update_step(p_index, "active")
		else:
			panel._active_plan_card.update_step(p_index, "error")
	if p_ok:
		panel._view.add_system(p_msg)
	else:
		panel._view.add_warning(p_msg)
	# Шаг уже записан на диск, поэтому карточка идёт без кнопок —
	# только «файл +N -M» с возможностью развернуть код.
	var p_diff = json.get("step_diff")
	if p_ok and p_diff is Dictionary:
		var p_diff_path := str((p_diff as Dictionary).get("path", ""))
		if p_diff_path == "":
			p_diff_path = str(json.get("changed_path", ""))
		panel._view.add_applied_diff(p_diff_path, p_diff)
	_sync_step(panel, json)
	if p_done:
		panel._end_plan_execution()
		panel._view.add_success(panel._t("plan_done"))
	elif p_stopped:
		panel._end_plan_execution()
		panel._view.add_warning(panel._t("plan_stopped_desc") % [p_index, p_total])
		panel._show_plan_rollback_dialog(p_chain, panel._t("plan_rb_step_desc") % [p_index, p_total])
	else:
		panel._request_plan_step()
	await panel.get_tree().process_frame


static func _sync_step(panel, json: Dictionary) -> void:
	var p_ch_path = json.get("changed_path")
	var p_ch_block = json.get("changed_block")
	if p_ch_path != null and p_ch_block != null and str(p_ch_block) != "":
		if panel._hl: panel._hl.apply(str(p_ch_path), str(p_ch_block))
	panel._force_reload_open_script()
	if p_ch_path != null:
		panel._auto_reload_changed_scene(str(p_ch_path))


static func stopped(panel, json: Dictionary, same_view: bool) -> void:
	var s_index = int(json.get("index", panel._plan_index))
	var s_total = int(json.get("total", panel._plan_total))
	var s_chain = str(json.get("chain_id", panel._plan_chain_id))
	panel._end_plan_execution()
	if not same_view: return
	panel._view.add_warning(panel._t("plan_stopped_manual") % [s_index, s_total])
	if s_index > 0:
		panel._show_plan_rollback_dialog(s_chain, panel._t("plan_rb_step_desc") % [s_index, s_total])
	await _scroll_if_current(panel)


static func _scroll_if_current(panel) -> void:
	var chat = panel._current_chat_id
	var generation = panel._chat_navigation_generation
	await panel.get_tree().process_frame
	if is_instance_valid(panel) and chat == panel._current_chat_id and generation == panel._chat_navigation_generation:
		panel._scroll_chat_to_end()
