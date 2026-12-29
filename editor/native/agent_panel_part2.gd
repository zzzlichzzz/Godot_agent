@tool
extends RefCounted

# Модуль agent_panel_part2: методы вынесены «пилой» split_gd из agent_panel.gd.
# Реализация живёт ЗДЕСЬ; в доноре на месте метода — тонкая обёртка,
# поэтому connect()/call() по исходным именам продолжают работать.
# Тело работает через параметр panel: к членам донора — panel.<член>,
# к другим методам донора — panel.<метод> (через его обёртку).

# --- константы, скопированные из донора (неизменяемы) ---
const ROLLBACK_URL = AgentServer.URL_CHAT_ROLLBACK
const ROLLBACK_PREVIEW_URL = AgentServer.URL_CHAT_ROLLBACK_PREVIEW
const CHECK_LOG_URL = AgentServer.URL_PROJECT_CHECK_LOG
const API_EXPORT_URL = AgentServer.URL_PROJECT_UPDATE_API_CACHE
const API_CACHE_STATUS_URL = AgentServer.URL_PROJECT_API_CACHE_STATUS
const PLAN_STOP_URL = AgentServer.URL_CHAT_PLAN_STOP
const PLAN_ROLLBACK_CHAIN_URL = AgentServer.URL_CHAT_PLAN_ROLLBACK_CHAIN
const PlanReplies = preload("agent_panel_plan_replies.gd")
const Transactions = preload("agent_panel_transactions.gd")
const RenameReplies = preload("agent_panel_rename_replies.gd")
const Preview = preload("agent_panel_preview.gd")
const AgentPanelRollback = preload("agent_panel_rollback.gd")

static func _response_requires_project_scan(kind: String) -> bool:
	return kind not in ['chat', 'read_decision', 'continuation', 'api_cache_status', 'rollback_preview']

static func _hide_plan_stop_button(panel) -> void:
	if panel._plan_stop_button:
		panel._plan_stop_button.visible = false

static func _on_plan_stop_pressed(panel) -> void:
	if panel._is_network_busy or not panel._plan_active: return
	if panel._plan_stop_button: panel._plan_stop_button.disabled = true
	if panel._request.send(panel, "plan_stop", PLAN_STOP_URL, {}) != OK:
		panel._log_error(panel._t("err_plan_step"))
		panel._end_plan_execution()

static func _note_autoload_removed(panel, json) -> void:
	# Откат мог оставить в project.godot висячую запись автозагрузки на файл,
	# которого больше нет (см. clean_dangling_autoloads на сервере) — сообщаем,
	# что она уже убрана, чтобы пользователь не искал причину ошибок автозагрузки сам.
	var removed = json.get("autoload_removed")
	if removed is Array and removed.size() > 0:
		panel._view.add_system(panel._t("autoload_cleaned") % ", ".join(removed))

static func _maybe_prompt_project_reload(panel, json) -> void:
	# project.godot изменился в обход обычного действия модели (откат, откат
	# цепочки, чистка автозагрузки) — эти правки видны Godot ТОЛЬКО после
	# перезапуска редактора/ручного "Reload Current Project", иначе автозагрузка
	# ещё долго будет ошибаться на устаревшие пути. Предлагаем перезапуск сразу.
	var touched := false
	if bool(json.get("project_godot_changed", false)):
		touched = true
	else:
		var pths = json.get("paths")
		if pths is Array:
			for pp in pths:
				if str(pp).ends_with("project.godot"):
					touched = true
					break
		var cp = json.get("changed_path")
		if cp != null and str(cp).ends_with("project.godot"):
			touched = true
	if not touched:
		return
	# Раньше здесь всплывал ConfirmationDialog поверх редактора. Теперь вопрос
	# показывается карточкой в чате — рядом с откатом, который его вызвал.
	if panel._view:
		panel._view.add_question_card(
			"reload_project",
			panel._t("reload_project_title"),
			panel._t("reload_project_text"),
			panel._t("reload_project_yes"),
			panel._t("reload_project_no"),
			func(): panel._on_reload_project_confirmed(),
			func(): pass
		)

static func _on_reload_project_confirmed(panel) -> void:
	panel._view.add_system(panel._t("reload_project_doing"))
	if panel._view: panel._view.flush()
	# true = перезапустить движок на том же проекте (Godot 4.3+); подхватывает
	# свежий project.godot (автозагрузки, main scene и т.п.) без ручных действий.
	EditorInterface.restart_editor(true)

static func _show_plan_rollback_dialog(panel, chain_id: String, desc: String) -> void:
	panel._plan_rollback_chain_id = chain_id
	# Вопрос показывается карточкой в чате вместо модального окна.
	# Тон "ask": это обычное подтверждение, а не предупреждение об аварии.
	if panel._view:
		panel._view.add_question_card(
			"plan_rollback",
			panel._t("plan_rb_title"),
			panel._t("plan_rb_text") % desc,
			panel._t("rb_yes"),
			panel._t("rb_no"),
			func(): panel._on_plan_rollback_confirmed(),
			func(): pass,
			"ask",
			["UndoRedo", "Undo", "Reload"]
		)

static func _on_plan_rollback_confirmed(panel) -> void:
	# v40: если сервер ранее ответил needs_force (файл менялся не из этой цепочки),
	# это повторное подтверждение уже означает согласие откатить принудительно —
	# раньше сюда всегда уходил force=false, и повторное нажатие «Да» просто
	# бесконечно повторяло тот же отказ (внешне выглядело так, будто кнопка не работает).
	if panel._plan_rollback_force_next:
		panel._view.add_warning(panel._t("force_rollback"))
		panel._send_plan_rollback_chain_request(true)
		return
	panel._send_plan_rollback_chain_request(false)

static func _send_plan_rollback_chain_request(panel, force: bool) -> void:
	if panel._is_network_busy: return
	var body = {"chain_id": panel._plan_rollback_chain_id, "force": force}
	panel._plan_rollback_force_next = false
	if panel._request.send(panel, "plan_rollback_chain", PLAN_ROLLBACK_CHAIN_URL, body) != OK:
		panel._log_error(panel._t("err_rollback"))

static func _on_message_rollback_requested(panel, entry_id: String) -> void:
	# Откат по клику на карточке ответа агента.
	# Карточка присылает АДРЕС своей записи в журнале изменений, поэтому
	# откатывается именно это изменение. Раньше адреса не было: сервер получал
	# просьбу «откатить последнее» и отменял самое свежее изменение проекта —
	# из другого сообщения, а иногда и из другого чата.
	# Сначала спрашиваем сервер, что именно будет отменено, и показываем это
	# в карточке подтверждения — вслепую ничего не откатывается.
	if panel._is_network_busy:
		# Молча игнорировать клик нельзя: пользователь решит, что кнопка сломана.
		panel._log_error(panel._t("wait_current"))
		return
	if entry_id == "":
		# Кнопки на таких карточках быть не должно (см. _wire_card_rollback),
		# но если она как-то появилась — лучше сказать честно, чем откатить
		# наугад чужое изменение.
		panel._log_error(panel._t("rb_no_target"))
		return
	panel._on_rollback_pressed(entry_id)

static func _show_battle_choice_summary(panel, data: Dictionary) -> void:
	if panel._view == null:
		return
	var selected := str(data.get("selected", "A"))
	var message = panel._t("battle_choice_scores") % [
		"Direct" if data.get("mode") == "direct" else "Battle",
		selected,
		int(data.get("score_a", 0)),
		int(data.get("score_b", 0)),
	]
	match str(data.get("reason", "")):
		"other_continues":
			message += " " + (panel._t("battle_choice_continues") % str(data.get("other", "")))
		"equal":
			message += " " + (panel._t("battle_choice_equal") % selected)
		"only_acceptable":
			message += " " + panel._t("battle_choice_only")
		"only_verifiable":
			message += " " + panel._t("battle_choice_verifiable")
		"not_verifiable":
			message += " " + (panel._t("battle_choice_unverifiable") % selected)
		_:
			message += " " + panel._t("battle_choice_higher")
	panel._view.add_hint(message)

static func _on_rollback_pressed(panel, entry_id: String = "") -> void:
	if panel._is_network_busy: return
	# Адрес отката запоминаем до ответа на предпросмотр: подтверждение придёт
	# позже, а откатить надо ровно то, на что нажали.
	panel._rollback_entry_id = entry_id
	if panel._rollback_force_next and panel._rollback_force_entry_id == entry_id:
		# Повторное нажатие после needs_force — откатываем без лишних вопросов.
		# Сравнение адреса обязательно: раньше «взведённый» force срабатывал на
		# нажатие у ЛЮБОГО другого сообщения и молча, без подтверждения,
		# перезаписывал правки пользователя.
		panel._view.add_warning(panel._t("force_rollback"))
		panel._send_rollback_request(true)
		return
	panel._rollback_force_next = false
	# Сначала спрашиваем сервер, ЧТО именно будет отменено (и из какого
	# чата было это изменение), чтобы не откатить вслепую чужую работу.
	var body := {}
	if entry_id != "":
		body["entry_id"] = entry_id
	if panel._request.send(panel, "rollback_preview", ROLLBACK_PREVIEW_URL, body) != OK:
		panel._log_error(panel._t("err_rollback"))

static func _send_rollback_request(panel, force: bool) -> void:
	var body = {"force": force}
	if panel._rollback_entry_id != "":
		body["entry_id"] = panel._rollback_entry_id
	panel._rollback_force_next = false
	if panel._request.send(panel, "rollback", ROLLBACK_URL, body) != OK:
		panel._log_error(panel._t("err_rollback"))

static func _show_rollback_dialog(panel, desc: String) -> void:
	# Вопрос об откате — карточкой в чате, а не модальным окном: так он
	# остаётся в истории рядом с изменением, которое откатывается.
	# Тон "ask": откат — обычное действие, а не авария. Раньше карточка была
	# жёлтой, со знаком «внимание», и рутинный откат выглядел как проблема.
	if panel._view:
		panel._view.add_question_card(
			"rollback",
			panel._t("rb_title"),
			desc,
			panel._t("rb_yes"),
			panel._t("rb_no"),
			func(): panel._on_rollback_confirmed(),
			func(): pass,
			"ask",
			["UndoRedo", "Undo", "Reload"]
		)

static func _on_rollback_confirmed(panel) -> void:
	panel._view.add_system(panel._t("rollback_msg"))
	panel._send_rollback_request(false)

static func _ensure_file_logging_enabled(panel) -> void:
	# Read-only inspection must never alter project.godot automatically.
	var base_on := bool(ProjectSettings.get_setting("debug/file_logging/enable_file_logging", false))
	var pc_on := bool(ProjectSettings.get_setting("debug/file_logging/enable_file_logging.pc", true))
	if not base_on and not pc_on:
		print("Godot Agent: файловое логирование выключено; включите его вручную для встроенных runtime errors.")

static func _on_check_log_pressed(panel) -> void:
	if panel._is_network_busy: return
	if panel._has_pending_action():
		panel._log_error(panel._t("resolve_action_first"))
		return
	panel._view.add_system(panel._t("reading_log"))
	panel._pending_log_send = false
	panel._auto_check = false
	panel._rollback_force_next = false
	if panel._request.send(panel, "check_log", CHECK_LOG_URL, {}) != OK:
		panel._log_error(panel._t("err_log_req"))

static func _check_api_cache_freshness(panel) -> void:
	if panel._is_network_busy:
		panel._schedule_api_cache_check_retry()
		return
	var body = {"godot_version": Engine.get_version_info().get("string", "")}
	if panel._request.send(panel, "api_cache_status", API_CACHE_STATUS_URL, body) != OK:
		panel._schedule_api_cache_check_retry()

static func _schedule_api_cache_check_retry(panel) -> void:
	panel._api_cache_check_attempts += 1
	if panel._api_cache_check_attempts > 8:
		return
	if panel._api_cache_check_timer == null:
		panel._api_cache_check_timer = Timer.new()
		panel._api_cache_check_timer.one_shot = true
		panel.add_child(panel._api_cache_check_timer)
		panel._api_cache_check_timer.timeout.connect(panel._check_api_cache_freshness)
	panel._api_cache_check_timer.wait_time = min(2.0 * panel._api_cache_check_attempts, 15.0)
	panel._api_cache_check_timer.start()

static func _on_export_api_pressed(panel) -> void:
	if panel._is_network_busy: return
	if panel._has_pending_action():
		panel._log_error(panel._t("resolve_action_first"))
		return
	panel._export_api_to_server(false)

# silent = true — тихий автоматический запуск при старте плагина (не блокирует сеть для пользователя,
# просто показывает одно сообщение, если реально пришлось пересобирать).
static func _export_api_to_server(panel, silent: bool) -> void:
	if not silent:
		panel._view.add_system(panel._t("api_export_sending"))
	var export_script = load(panel.get_script().resource_path.get_base_dir() + "/agent_api_export.gd")
	var classes: Dictionary = export_script.export_classes()
	# Bound both representations; the server retains its global 1 MB HTTP limit.
	var raw := JSON.stringify(classes).to_utf8_buffer()
	if raw.size() > 8 * 1024 * 1024:
		panel._log_error(panel._t("api_export_err"))
		return
	var encoded := Marshalls.raw_to_base64(raw.compress(FileAccess.COMPRESSION_GZIP))
	if encoded.length() > 900000:
		panel._log_error(panel._t("api_export_err"))
		return
	var body = {
		"classes_gzip_base64": encoded,
		"godot_version": Engine.get_version_info().get("string", ""),
	}
	if panel._request.send(panel, "api_export", API_EXPORT_URL, body) != OK:
		panel._log_error(panel._t("api_export_err"))

static func _request_write_report(panel, ticket: Dictionary, legacy_rename: bool) -> void:
	if ticket.get("chat_id") != panel._current_chat_id: return
	var kind := "rename_report" if legacy_rename else "write_report"
	var route := "/rename/report" if legacy_rename else "/report"
	if panel._request.send(panel, kind, AgentServer.URL_CHAT + route, ticket, true) != OK:
		panel._view.add_warning(panel._t("rename_report_missing"))

static func _request_continuation(panel, ticket: Dictionary) -> void:
	if ticket.get("chat_id") != panel._current_chat_id: return
	panel._view.add_system("Продолжаю исходную задачу после подтверждённого шага…")
	if panel._request.send(panel, "continuation", AgentServer.URL_CHAT + "/continue", ticket, true) != OK:
		panel._view.add_warning("Не удалось автоматически продолжить задачу; исходное изменение сохранено.")

static func _on_request_completed(panel, kind: String, new_chat: bool, result: int, response_code: int,
		body: PackedByteArray, same_view := true) -> void:
	var response_str = body.get_string_from_utf8()
	# Only an object is a reply. Do not log parser errors on an empty or damaged response.
	var json = null
	if result == OK and not response_str.is_empty():
		var parser := JSON.new()
		if parser.parse(response_str) == OK and parser.data is Dictionary:
			json = parser.data
	if new_chat:
		if kind == "read_decision": preload("agent_read_consent.gd").finish(panel, false)
		panel._view.clear_pending_system()
		# A preview can finish just before Stop reaches the listener. Keep its
		# controls in the originating chat rather than orphan a pending write.
		if not (json is Dictionary and json.get("pending_confirmation", false)):
			panel._on_chat_new_pressed()
			return
		panel._view.add_warning(panel._t("resolve_action_first"))
	if kind == "read_decision" and panel._view:
		preload("agent_read_consent.gd").finish(panel, response_code == 200 and json is Dictionary)
	if kind in ["rename_report", "write_report"]:
		if response_code == 200 and json is Dictionary and json.get("answer", "") != "":
			panel._view.add_agent_message(str(json.answer))
		else:
			panel._view.add_warning(panel._t("rename_report_missing"))
		if json is Dictionary and json.has("transcript_warning"):
			panel._view.add_warning(str(json.transcript_warning))
		return

	if response_code == 200 and json != null:
		if kind == "chat" and not json.get("site_mismatch", false): panel._manual_sign_in = false
		# Сохраняем общий scan для квитанций с неизвестным составом изменений.
		if _response_requires_project_scan(kind):
			EditorInterface.get_resource_filesystem().scan()

		if same_view and bool(json.get("site_mismatch", false)):
			panel._handle_site_mismatch(str(json.get("site", "")), str(json.get("prompt", "")))
			return
		if kind in ["chat", "read_decision", "continuation"] and not json.has("read_request"):
			panel._finish_chat_send()
		if same_view and kind in ["chat", "read_decision", "continuation", "confirm"]:
			var transcript_warning := str(json.get("transcript_warning", ""))
			if transcript_warning != "":
				if panel._view:
					panel._view.add_system(transcript_warning)
				panel._notify(transcript_warning, "error")

		if kind == "init":
			panel._view.add_success(panel._t("reinit_done"))
			return
		await _success(panel, kind, json, same_view)
	else:
		await _failure(panel, kind, response_code, json, same_view)


static func _success(panel, kind: String, json: Dictionary, same_view: bool) -> void:
	match kind:
		"confirm":
			if bool(json.get("plan_started", false)):
				await PlanReplies.started(panel, json, same_view)
				return
			if Transactions.execute(panel, json): return
			if panel._last_pending_action_type != "" or not same_view:
				Transactions.sync_receipt(panel, json, same_view)
			if not same_view: return
		"plan_step":
			await PlanReplies.step(panel, json, same_view)
			return
		"plan_stop":
			await PlanReplies.stopped(panel, json, same_view)
			return
		"rollback_preview", "rollback", "plan_rollback_chain":
			await AgentPanelRollback.handle_success(panel, kind, json, same_view)
			return
		"check_log":
			await _log_reply(panel, json)
			return
	if kind in Transactions.FINALIZE:
		Transactions.finalized(panel, kind, json)
		return
	if kind in RenameReplies.KINDS:
		RenameReplies.received(panel, kind, json)
		return
	if kind == "api_export":
		var cnt := int(json.get("classes_count", 0))
		panel._view.add_success(panel._t("api_export_done") % cnt)
		return

	if kind == "api_cache_status":
		panel._api_cache_check_attempts = 0
		var has_cache = bool(json.get("has_cache", false))
		var cached_version = str(json.get("cached_version", ""))
		var current_version = Engine.get_version_info().get("string", "")
		if not has_cache or cached_version != current_version:
			panel._export_api_to_server(true)
		return
	if kind == "runtime_check_bind":
		panel._execute_bound_runtime_check(json)
		return

	if kind == "runtime_result":
		panel._pending_runtime_request = {}
		if panel._runtime_timeout_timer:
			panel._runtime_timeout_timer.stop()

	if kind == "runtime_check_result":
		panel._clear_runtime_check_state()
	await _chat_reply(panel, kind, json)


static func _log_reply(panel, json: Dictionary) -> void:
	var was_auto = panel._auto_check
	panel._auto_check = false
	var found := int(json.get("found", 0))
	var log_info := str(json.get("log_time", "?"))
	if found == 0:
		if was_auto:
			panel._view.add_system(panel._t("log_auto_ok") % log_info)
		else:
			panel._view.add_success(panel._t("log_ok") % log_info)
	else:
		var head = panel._t("log_errs_auto") if was_auto else panel._t("log_errs")
		panel._view.add_system(head + str(found) + " (" + panel._t("log_from") + " " + log_info + ")\n" + str(json.get("summary", "")))
		if panel.action_label and panel.pending_action_box:
			var desc_text = panel._t("send_errors_q") % str(found)
			panel._set_pending_action(true, desc_text)
			panel._pending_log_send = true
			panel._guard_confirm_buttons()
			panel._view.add_confirmation_card(
				desc_text,
				func(): panel._on_confirm_pressed(),
				func(): panel._on_reject_pressed()
			)
	await panel.get_tree().process_frame


static func _chat_reply(panel, kind: String, json: Dictionary) -> void:
	# Текстовый ответ ИИ (не печатаем пустые ответы)
	var has_answer: bool = json.has("answer") and json["answer"] != null and str(json["answer"]) != ""
	if has_answer:
		# history_entry_id есть только у сообщения о ПРИМЕНЁННОМ изменении
		# (ответ на подтверждение действия или шаг плана). Именно оно и
		# получает кнопку отката, и именно своё изменение откатывает.
		# Обычный ответ модели приходит без адреса — кнопки у него нет.
		panel._view.add_agent_message(str(json["answer"]),
			str(json.get("history_entry_id", "")))
	var battle_choice = json.get("battle_choice")
	if battle_choice is Dictionary:
		panel._show_battle_choice_summary(battle_choice)

	# Промежуточное подтверждение файла из пачки на чтение:
	# сервер НЕ ходил в браузер, просто спрашивает про следующий файл.
	if json.get("read_request") is Dictionary:
		preload("agent_read_consent.gd").offer(panel, json.read_request)
		return
	if has_answer: panel._request_chats("titles", {}, false)
	var nxt = json.get("next_confirmation")
	if nxt != null and panel.action_label and panel.pending_action_box:
		var desc = str(nxt.get("description", panel._t("agent_wants_file")))
		panel._set_pending_action(true, desc)
		panel._guard_confirm_buttons()
		panel._view.add_confirmation_card(
			desc,
			func(): panel._on_confirm_pressed(),
			func(): panel._on_reject_pressed()
		)
		await panel.get_tree().process_frame
		return

	# WRITE-действие, требующее подтверждения
	var pending = json.get("pending_action")
	if pending != null and panel.action_label and panel.pending_action_box:
		if not Preview.offer(panel, pending, json): return
	elif panel.pending_action_box:
		panel._set_pending_action(false)
		# Ни текста, ни действий — не молчим, чтобы ответ не "пропадал" бесследно.
		if not has_answer and (kind == "chat" or kind == "confirm"):
			panel._view.add_system(panel._t("empty_response"))

	if kind == "confirm" and json.get("continuation_request") is Dictionary:
		_request_continuation(panel, json.continuation_request)
	elif kind == "confirm" and json.get("continuation_limit", false):
		panel._view.add_warning("Достигнут предел автоматического продолжения. Уже подтверждённые изменения сохранены.")
	elif kind == "confirm" and json.get("report_request", json.get("rename_report_request")) is Dictionary:
		_request_write_report(panel, json.get("report_request", json.get("rename_report_request")), json.has("rename_report_request"))
	await panel.get_tree().process_frame


static func _failure(panel, kind: String, response_code: int, json, same_view: bool) -> void:
	if kind in ["plan_step", "plan_stop"]:
		panel._end_plan_execution()
		if not same_view: return
	if kind == "plan_rollback_chain" and not same_view: return
	if kind in Transactions.FINALIZE:
		Transactions.refused(panel, kind, response_code, json)
		return
	if kind in RenameReplies.KINDS:
		RenameReplies.refused(panel, kind, response_code, json)
		return
	if kind == "continuation":
		if panel._view:
			panel._view.clear_pending_system()
			var detail := str(json.get("error", "")) if json is Dictionary else ""
			panel._view.add_warning("Не удалось продолжить задачу. Уже подтверждённые изменения сохранены; следующий шаг не применён." + (" " + detail if detail != "" else ""))
	elif kind in ["chat", "read_decision"]:
		# Неудачная отправка (таймаут, сервер не ответил, не-200 ответ):
		# снимаем «Агент анализирует проект...» и сообщаем об ошибке, иначе
		# строка висит вечно и выглядит как бесконечный коннект (v107).
		if panel._view:
			panel._view.clear_pending_system()
			if not (json is Dictionary and json.get("error") is String and not json.error.is_empty()):
				panel._view.add_system(panel._t("err_send"))
		panel._restore_chat_draft()
		if json is Dictionary and json.get("details", {}).get("retry_prompt", false):
			panel._view.add_warning(str(json.get("error", "")) + " Чтобы повторить, нажмите «Отправить».")
			return
	if kind == "runtime_check_bind":
		panel._send_runtime_check_result("bridge_unavailable", {})
		return
	if kind == "runtime_check_result":
		if response_code in [400, 403, 409, 410, 413]:
			panel._log_error("Сервер окончательно отклонил результат локальной игровой проверки.")
			panel._clear_runtime_check_state()
		else:
			panel._log_error("Сервер временно не принял результат; отправка будет повторена.")
		return
	if kind == "runtime_result":
		panel._pending_runtime_request = {}
		if panel._runtime_timeout_timer:
			panel._runtime_timeout_timer.stop()
		panel._log_error("Runtime inspection завершён без ответа модели: " + str(response_code))
		return
	if kind == "check_log" and panel._auto_check:
		# Авто-проверка не спамит в чат: нет лога, лог уже отправлялся,
		# сервер занят или выключен — просто тихо пропускаем.
		panel._auto_check = false
		if json and json.has("error"):
			print("Авто-проверка лога пропущена: ", str(json["error"]))
		return
	if kind == "api_cache_status":
		panel._schedule_api_cache_check_retry()
		return
	if kind == "confirm":
		if panel._last_pending_action_type not in ["edit_scene", "create_scene", "rename_node", "reparent_node", "delete_node", "edit_project_settings", "edit_resource", "inspect_runtime", "run_check"]:
			panel._reopen_scenes_after_write()  # v49: действие не выполнено — вернуть закрытые сцены
		if not same_view:
			panel._notify(panel._t("srv_error") % str(response_code), "error")
			return
	var err_msg = panel._t("srv_no_reply")
	if json and json.has("error") and json["error"] != null:
		err_msg = str(json["error"])
	if kind in ["rollback", "plan_rollback_chain"]:
		await AgentPanelRollback.handle_error(panel, kind, json, response_code, err_msg)
		return
	panel._log_error((panel._t("srv_error") % str(response_code)) + err_msg)

static func _log_error(panel, msg: String) -> void:
	# Раньше текст уходил в chat_log — а его прячет agent_chat_view.setup(),
	# поэтому ВСЕ ошибки были невидимы пользователю. Теперь это карточка в чате.
	if panel._view:
		panel._view.flush()
		panel._view.add_error(panel._t("error_prefix") + msg)
	else:
		# Панель ещё не собрана — хотя бы не теряем текст ошибки молча.
		push_error("[Godot Agent] " + msg)

static func _scroll_chat_to_end(panel) -> void:
	# Раньше здесь дёргался chat_log.scroll_to_line(), но ChatLog скрыт —
	# прокрутка уходила в невидимый узел. Карточки прокручивает сам вид чата.
	if panel._view:
		panel._view.scroll_to_end()

static func _guard_confirm_buttons(panel) -> void:
	# Защита от случайных быстрых/двойных кликов: когда появляется НОВОЕ
	# подтверждение, кнопки ненадолго блокируются, чтобы второй клик по
	# инерции не одобрил следующее действие мгновенно.
	# ВАЖНО: без await/корутин. При перезагрузке плагина Godot отменял
	# приостановленный await — и кнопки навсегда оставались серыми.
	if not panel.confirm_button or not panel.reject_button:
		return
	panel.confirm_button.disabled = true
	panel.reject_button.disabled = true
	panel._guard_until_msec = Time.get_ticks_msec() + 700
	if panel._guard_timer:
		panel._guard_timer.stop()
		panel._guard_timer.wait_time = 0.7
		panel._guard_timer.start()

static func _on_guard_timeout(panel) -> void:
	if not panel._is_network_busy and panel.confirm_button and panel.reject_button:
		panel.confirm_button.disabled = false
		panel.reject_button.disabled = false

static func _reconcile_confirm_buttons(panel) -> void:
	# Страховка на случай, если таймер-охранник не сработал из-за
	# перезагрузки скрипта: раз в секунду проверяем и возвращаем кнопки,
	# если окно подтверждения открыто, сеть свободна и время охраны прошло.
	if not panel.confirm_button or not panel.reject_button:
		return
	if not panel._has_pending_action():
		return
	if panel._is_network_busy:
		return
	if Time.get_ticks_msec() >= panel._guard_until_msec and (panel.confirm_button.disabled or panel.reject_button.disabled):
		panel.confirm_button.disabled = false
		panel.reject_button.disabled = false

static func _auto_reload_changed_scene(panel, p: String) -> void:
	# v46: агент изменил сцену на диске — если она открыта в редакторе, перечитываем
	# её САМИ, чтобы пользователю не приходилось вручную отвечать на вопрос
	# «файлы изменены снаружи — перезагрузить?» после каждого действия агента.
	#
	# ЗАДАЧА 1: молча перезагружать нельзя. Если в открытой сцене есть
	# несохранённые правки пользователя, reload_scene_from_path их уничтожит
	# без вопроса — это единственное место в плане с риском потери данных.
	if not (p.ends_with(".tscn") or p.ends_with(".scn")):
		return
	if not FileAccess.file_exists(p):
		return
	for sp in EditorInterface.get_open_scenes():
		if str(sp) != p:
			continue
		if panel._scene_reload_would_lose_edits(p):
			panel._scene_reload_blocked_notice(p)
			return
		EditorInterface.reload_scene_from_path(p)
		panel._mark_scene_clean(p)
		return

## Есть ли в открытой сцене p правки, которые потеряются при перезагрузке.
##
## Публичного `is_scene_dirty()` в Godot 4.6 нет: `EditorUndoRedoManager.
## is_history_unsaved()` существует только в C++ и в скрипты не выведена.
## Поэтому чистота выводится из публичного UndoRedo.get_version():
##   - версия 0 — сцена открыта и ни разу не менялась, терять нечего;
##   - версия совпадает с записанной при последнем сохранении — тоже чисто;
##   - всё остальное (правки есть, а когда сцену сохраняли плагин не видел) —
##     считается грязной. Ложное «грязно» стоит одного лишнего сообщения,
##     ложное «чисто» стоит пользователю его работы.
static func _scene_reload_would_lose_edits(panel, p: String) -> bool:
	if not (p.ends_with(".tscn") or p.ends_with(".scn")):
		return false
	var root := EditorInterface.get_edited_scene_root()
	if root == null or str(root.get_scene_file_path()) != p:
		# Редактируемая сцена — другая или её нет вовсе: несохранённые правки
		# пользователя живут только в ней, терять нечего.
		return false
	var history = panel._scene_history(root)
	if history == null:
		return true
	# Пустая история — правок не было: сцена на диске и в памяти одно и то же.
	# Именно этот случай и ломала первую версию проверки: версия истории у
	# только что открытой сцены равна 1, а не 0, хотя правок нет.
	if int(history.get_history_count()) == 0:
		return false
	if panel._scene_saved_versions.has(p):
		return int(panel._scene_saved_versions[p]) != int(history.get_version())
	return true

## История отмены редактируемой сцены; null, если её не узнать.
##
## Тип возврата объявлен ЯВНО. Без него вызывающий `var history := ...` не
## выводится: get_history_undo_redo() отдаёт Object, а не UndoRedo, и Godot
## отказывается угадывать. Такая ошибка не видна ни в --check-only на
## agent_entry.gd (он не подтягивает панель статически), ни в 109 проверках
## обвязки — панель просто молча не грузится, и у пользователя исчезает чат.
static func _scene_history(panel, root: Node) -> UndoRedo:
	var manager := EditorInterface.get_editor_undo_redo()
	if manager == null:
		return null
	return manager.get_history_undo_redo(manager.get_object_history_id(root))

## Версия истории отмены редактируемой сцены p; -1, если её не узнать.
static func _scene_undo_version(panel, p: String) -> int:
	var root := EditorInterface.get_edited_scene_root()
	if root == null or str(root.get_scene_file_path()) != p:
		return -1
	var history = panel._scene_history(root)
	if history == null:
		return -1
	return int(history.get_version())

## Запомнить, что сцену p только что сохранили или перечитали с диска.
static func _mark_scene_clean(panel, p: String) -> void:
	var version = panel._scene_undo_version(p)
	if version >= 0:
		panel._scene_saved_versions[p] = version

## Сигнал EditorPlugin.scene_saved: пользователь нажал Ctrl+S — это тоже
## сохранение, и после него вернуть сцену можно.
static func _on_editor_scene_saved(panel, path: String) -> void:
	if path != "":
		panel._mark_scene_clean(path)
		# Исполнитель сцены ведёт ту же таблицу версий для восстановления
		# после неудачной транзакции — иначе он считал бы уже сохранённую
		# сцену грязной и пропускал авто-восстановление.
		if panel._scene_executor and panel._scene_executor.has_method("note_scene_saved"):
			panel._scene_executor.call("note_scene_saved", path)

## Сказать в чате, почему сцена не перечитана. Молчание здесь выглядело бы
## как «агент забыл про мою сцену», и пользователь стал бы искать причину.
static func _scene_reload_blocked_notice(panel, p: String) -> void:
	var message = panel._t("scene_reload_blocked") % p
	push_warning("[Godot Agent] " + message)
	if panel._view:
		panel._view.add_warning(message)
