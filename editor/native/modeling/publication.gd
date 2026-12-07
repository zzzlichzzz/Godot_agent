@tool
extends Node
## Full immutable file preview. This UI never writes game files or runs a model reply.
var workspace: Control
signal files_changed(paths: Array)
var source_suffix := ".gamodel.json"
var default_path := "res://models/model/model.gamodel.json"
var resource_note := "Открытие не импортирует правки .tscn обратно в исходник."
var automatic_enabled := true
var automatic_toggle: CheckButton
var permission_generation := 0
var preview_enabled := true
var preview_toggle: CheckButton
var _static_path := ""
var _static_groups: Array = []
var _static_identity: Dictionary = {}
const MAX_FILE := 4 * 1024 * 1024
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func add_toggle(parent: Control) -> void:
	automatic_toggle = CheckButton.new()
	automatic_toggle.text = "Файлы без подтверждений"
	automatic_toggle.tooltip_text = "Разрешаю сохранять текущие графику/модель и их ресурсы Godot без повторного диалога. Включено по умолчанию. Только этот проект и редакторы: не код, настройки или произвольные AI-команды. Журнал, конфликты и файловый откат сохраняются. Передача данных AI/MCP — отдельное разрешение."
	automatic_toggle.set_pressed_no_signal(automatic_enabled)
	parent.add_child(automatic_toggle)
	automatic_toggle.toggled.connect(set_automatic)
	if source_suffix == ".gamodel.json":
		preview_toggle = CheckButton.new()
		preview_toggle.text = "Сцена просмотра модели"
		preview_toggle.tooltip_text = "При сохранении добавить model_previews/<model_id>/preview.tscn с камерой, светом и управлением готовыми анимациями. Без AI и без изменения модели/настроек. Нужен установленный аддон. Отключение не удаляет прежние просмотры."
		preview_toggle.set_pressed_no_signal(preview_enabled)
		parent.add_child(preview_toggle)
		preview_toggle.toggled.connect(set_preview)
		var button := Ui.button(parent,"Экспорт статики…",choose_static_save)
		button.tooltip_text = "Объединить только выбранные группы в экспортированной сцене. Исходник и подвижные группы сохраняются. Всегда с preview."
		var glb_button := Ui.button(parent,"Экспорт GLB…",choose_glb_save)
		glb_button.tooltip_text = "Создать самодостаточный glTF 2.0 бинарный GLB с PNG и анимациями в одной preview/confirm/rollback транзакции."

func choose_static_save() -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	var captured := _permission()
	workspace._working = true
	var answer: Dictionary = await workspace.client.command("publish_groups")
	workspace._working = false
	if not _unchanged(captured) or not workspace._answer(answer): return
	if int(answer.result.revision) != workspace.client.revision: return
	if _static_identity != workspace.client.identity:
		_static_identity = workspace.client.identity.duplicate(true)
		_static_groups.clear()
		_static_path = ""
	var dialog := ConfirmationDialog.new()
	dialog.title = "Статические группы — только для этого экспорта"
	dialog.ok_button_text = "Подготовить полный preview"
	dialog.dialog_hide_on_ok = false
	var box := VBoxContainer.new()
	Ui.label(box,"Исходник остаётся редактируемым. Сливаются только прямые видимые непрозрачные детали выбранной группы.\nВложенные группы (например крышка), скрытые и прозрачные детали остаются отдельно.\nОтдельное движение объединённых деталей в .tscn недоступно. Это не weld и не исправление z-fighting.\nОбычное последующее сохранение без выбора групп снова экспортирует отдельные детали.",true)
	var input := LineEdit.new()
	input.name = "StaticExportPath"
	input.text = workspace._state.get("source_path",default_path)
	if not _static_path.is_empty(): input.text = _static_path
	if input.text.is_empty(): input.text = default_path
	T.style_input(input)
	box.add_child(input)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0,180)
	box.add_child(scroll)
	var list := VBoxContainer.new()
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(list)
	var choices: Array = []
	for row in answer.result.items:
		var check := CheckBox.new()
		check.text = "%s · %s · подходящих деталей: %d" % [row.name,row.id,int(row.eligible_parts)]
		check.disabled = not row.eligible
		check.tooltip_text = row.reason
		check.set_meta("static_group_id",row.id)
		check.button_pressed = row.eligible and _static_groups.has(row.id)
		list.add_child(check)
		choices.append(check)
		check.toggled.connect(func(_value): _static_ready(dialog,choices))
	if choices.is_empty(): Ui.label(list,"Создайте группу минимум из двух неподвижных деталей.",true)
	var error := Ui.label(box,"",true)
	Ui.style_dialog(dialog,box)
	_static_ready(dialog,choices)
	dialog.confirmed.connect(func():
		var ids: Array = []
		for check in choices:
			if not check.disabled and check.button_pressed: ids.append(check.get_meta("static_group_id"))
		if ids.is_empty() or not _unchanged(captured): return
		_static_path = input.text.strip_edges()
		_static_groups = ids.duplicate()
		dialog.hide()
		if await prepare(_static_path,Callable(),ids):
			dialog.queue_free()
		elif _unchanged(captured):
			error.text = workspace.status.text
			Ui.popup(dialog,Vector2i(760,480))
		else: dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	Ui.popup(dialog,Vector2i(760,480))

func _static_ready(dialog: ConfirmationDialog, choices: Array) -> void:
	dialog.get_ok_button().disabled = not choices.any(func(check): return not check.disabled and check.button_pressed)

func set_automatic(enabled: bool) -> void:
	automatic_enabled = enabled
	permission_generation += 1
	if is_instance_valid(automatic_toggle): automatic_toggle.set_pressed_no_signal(enabled)

func set_preview(enabled: bool) -> void:
	preview_enabled = enabled
	permission_generation += 1
	if is_instance_valid(preview_toggle): preview_toggle.set_pressed_no_signal(enabled)

func _permission() -> Dictionary:
	var safety: Dictionary = {}
	if source_suffix==".gamodel.json" and workspace.get("safety")!=null:
		safety=workspace.safety.publication_context()
	return {"identity":workspace.client.identity.duplicate(true),"revision":workspace.client.revision,
		"port":workspace.client.local_port,"generation":permission_generation,"enabled":automatic_enabled,"safety":safety,
		"include_preview":source_suffix==".gamodel.json" and preview_enabled}

func _unchanged(snapshot: Dictionary) -> bool:
	if snapshot.is_empty() or snapshot == _permission(): return true
	workspace.status.text = "Публикация отменена: документ, подключение или разрешение изменились."
	return false

func save_changes_if_allowed() -> void:
	if not automatic_enabled or workspace._working or not workspace._state.get("dirty",false): return
	var path: String = workspace._state.get("source_path","")
	if path.is_empty():
		workspace.status.text += " · Для первой записи выберите путь через Сохранить; повторного разрешения не потребуется."
		return
	await prepare(path)

func choose_save(after_save: Callable = Callable()) -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	var previous: String = workspace._state.get("source_path","")
	if automatic_enabled and not previous.is_empty():
		await prepare(previous,after_save)
		return
	_path_dialog("Сохранить исходник и ресурсы Godot",workspace._state.get("source_path",""),
		func(path): await prepare(path,after_save))

func choose_glb_save() -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	var previous: String = workspace._state.get("source_path","")
	_path_dialog("Сохранить исходник, сцену и GLB",previous,func(path):
		await prepare(path,Callable(),[],true,true))

func choose_open() -> void:
	if workspace._working: return
	_path_dialog("Открыть редактируемый исходник","",func(path):
		workspace._working = true
		var answer: Dictionary = await workspace.client.command("open",{
			"request_id":workspace.client.request_id(),"chat_id":"manual","path":path})
		workspace._working = false
		if workspace._answer(answer):
			workspace._selection.clear()
			await workspace.refresh())

func _path_dialog(title: String, previous: String, callback: Callable) -> void:
	var dialog := ConfirmationDialog.new()
	dialog.title = title
	dialog.ok_button_text = "Продолжить"
	var box := VBoxContainer.new()
	var note := Label.new()
	note.text = "Путь внутри текущей игры, res://…/имя%s.\n%s\nТекущий черновик останется доступным в восстановлении." % [source_suffix,resource_note]
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(note)
	var input := LineEdit.new()
	input.text = previous if not previous.is_empty() else default_path
	T.style_input(input)
	box.add_child(input)
	Ui.style_dialog(dialog,box)
	dialog.confirmed.connect(func(): callback.call(input.text.strip_edges()); dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	Ui.popup(dialog,Vector2i(680,220))
	input.grab_focus()

func prepare(path: String, after_save: Callable = Callable(), static_groups: Array = [], require_preview: bool = false, include_glb: bool = false, preview_option: Variant = null) -> bool:
	if workspace._working or workspace.client.identity.is_empty(): return false
	var permission := _permission()
	workspace._working = true
	workspace.status.text = "Подготовка одной файловой транзакции. Игра пока не изменяется…"
	var args := {"path":path}
	if source_suffix == ".gamodel.json":
		args["include_preview"] = permission.include_preview if preview_option == null else bool(preview_option)
	if not static_groups.is_empty(): args["merge_groups"] = static_groups.duplicate()
	if include_glb: args["include_glb"] = true
	var safe_required: bool = permission.safety.get("enabled",false)
	if safe_required: args["safety_request"]=permission.safety.request.duplicate(true)
	var answer: Dictionary = await workspace.client.command("publish_prepare",args)
	workspace._working = false
	if not _unchanged(permission) or not workspace._answer(answer): return false
	# Compilation changes leaf addressability: always show its complete immutable plan,
	# even when the user separately permits ordinary artwork autosaves.
	await show_preview(answer["result"],after_save,permission if static_groups.is_empty() and not require_preview and not safe_required else {})
	return true

func _read_bytes(plan: Dictionary, file: Dictionary, side: String, context: Dictionary = {}) -> Dictionary:
	var raw := PackedByteArray()
	var total := int(file[side + "_bytes"])
	if total < 0 or total > MAX_FILE:
		workspace.status.text = "Preview превышает существующий файловый лимит. Подтверждение недоступно."
		return {"ok":false}
	var offset := 0
	while true:
		if not _unchanged(context): return {"ok":false}
		var answer: Dictionary = await workspace.client.command("publish_preview",{
			"plan_id":plan["plan_id"],"digest":plan["digest"],"path":file["path"],
			"side":side,"offset":offset,"limit":32768})
		if not _unchanged(context): return {"ok":false}
		if not workspace._answer(answer): return {"ok":false}
		var page: Dictionary = answer["result"]
		var part := Marshalls.base64_to_raw(page["bytes_b64"])
		if int(page["total_bytes"]) != total or part.size() > 32768 or raw.size() + part.size() > total:
			workspace.status.text = "Повреждена страница preview. Подтверждение недоступно."
			return {"ok":false}
		raw.append_array(part)
		if page["next_offset"] == null: break
		if part.is_empty() or int(page["next_offset"]) != raw.size():
			workspace.status.text = "Повреждена последовательность preview. Подтверждение недоступно."
			return {"ok":false}
		offset = raw.size()
	if raw.size() != total:
		workspace.status.text = "Неполный preview. Подтверждение недоступно."
		return {"ok":false}
	var expected: String = file[side + "_sha256"]
	var hashing := HashingContext.new()
	hashing.start(HashingContext.HASH_SHA256)
	if not raw.is_empty(): hashing.update(raw)
	var actual := hashing.finish().hex_encode()
	if (not expected.is_empty() and actual != expected) or (expected.is_empty() and total != 0):
		workspace.status.text = "Digest содержимого preview не совпал. Подтверждение недоступно."
		return {"ok":false}
	return {"ok":true,"bytes":raw}

func _text(raw: PackedByteArray) -> String:
	return preload("publication_bytes.gd").text(raw)

func show_preview(plan: Dictionary, after_save: Callable = Callable(), permission: Dictionary = {}) -> void:
	if workspace._working: return
	if not _unchanged(permission): return
	var context := _permission()
	workspace._working = true
	workspace.status.text = "Загрузка полного before/after; разрешение записи ещё не дано…"
	var contents: Array = []
	var invalid_glb := false
	for file in plan["files"]:
		var before := await _read_bytes(plan,file,"before",context)
		var after := await _read_bytes(plan,file,"after",context)
		if not before.get("ok",false) or not after.get("ok",false):
			workspace._working = false
			return
		var before_text := _text(before["bytes"])
		var after_text := _text(after["bytes"])
		if file["path"].ends_with(".glb"):
			before_text = preload("publication_bytes.gd").glb_summary(before["bytes"])
			after_text = preload("publication_bytes.gd").glb_summary(after["bytes"])
			if not after_text.begins_with("GLB 2.0"): invalid_glb = true
		contents.append({"before":before_text,"after":after_text,"file":file,
			"before_raw":before["bytes"],"after_raw":after["bytes"]})
	workspace._working = false
	if permission.get("enabled",false):
		if permission != _permission():
			workspace.status.text = "Автозапись отменена: документ, порт или разрешение изменились. Подготовленный план не применён."
			return
		await _decide(plan,true,after_save)
		return
	var dialog := ConfirmationDialog.new()
	dialog.title = "Полный preview файловой транзакции"
	dialog.ok_button_text = "Подтвердить запись всех %d файлов" % plan["files"].size()
	dialog.cancel_button_text = "Отказаться — не писать игру"
	var available: Vector2i = workspace.get_window().size
	var popup_size := Vector2i(clampi(available.x-80,320,1120),clampi(available.y-80,300,760))
	var box := VBoxContainer.new()
	var note := RichTextLabel.new()
	note.custom_minimum_size = Vector2(0,128)
	note.selection_enabled = true
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.text = "Plan: %s\nDigest: %s\nКаталоги: %s\nВсе before/after загружены целиком. Ручные правки выходных ресурсов будут заменены; обратно в исходник они не переносятся. Undo документа не откатывает эти файлы." % [
		plan["plan_id"],plan["digest"],str(plan["directories"])]
	if plan["files"].any(func(file): return file["path"].ends_with(".glb")):
		note.text += "\nGLB показан как ограниченная структурная сводка; точные полные bytes загружены и сверены по SHA256."
	if plan.has("optimization"):
		var stats: Dictionary = plan.optimization
		note.text += "\nСтатические группы: %s · mesh-узлы %d → %d. Это не обещание FPS; исходник сохранён без объединения." % [str(stats.static_groups),int(stats.source_meshes),int(stats.output_meshes)]
		note.text += " Только этот экспорт: обычное сохранение снова создаст отдельные детали."
	var can_confirm: bool = plan.get("confirmation_available",true) and not invalid_glb
	if invalid_glb:
		note.text += "\nGLB не прошёл structural preview: запись этого плана заблокирована."
		dialog.get_ok_button().disabled = true
	elif not can_confirm:
		note.text += "\nСессия или модель изменились: старый план доступен только для просмотра. Нужна новая подготовка и полный preview."
		dialog.get_ok_button().disabled = true
		dialog.cancel_button_text = "Закрыть — не применять старый план"
	box.add_child(note)
	if plan.has("optimization"):
		var once := Ui.label(box,"Только этот экспорт: обычное сохранение снова создаст отдельные детали.")
		once.name = "StaticOneShotNotice"
	if not can_confirm:
		var readonly := Ui.label(box,"Старый план — только просмотр. Переподготовьте новый план и проверьте полный preview.")
		readonly.name = "RecoveredViewOnlyNotice"
	if not can_confirm and not invalid_glb and plan.has("reprepare"):
		var retry := Ui.button(box,"Переподготовить — новый план и полный preview",func():
			if not _unchanged(context): return
			dialog.hide(); dialog.queue_free()
			await prepare(plan.reprepare.path,Callable(),plan.reprepare.merge_groups,true,plan.reprepare.get("include_glb",false),plan.reprepare.get("include_preview",false)))
		retry.name = "RepreparePublication"
	var tabs := TabContainer.new()
	tabs.custom_minimum_size = Vector2(popup_size.x-40,maxi(100,popup_size.y-260))
	tabs.size_flags_vertical = Control.SIZE_EXPAND_FILL
	box.add_child(tabs)
	for entry in contents:
		var split := HSplitContainer.new()
		split.name = entry["file"]["path"].get_file()
		tabs.add_child(split)
		for side in ["before","after"]:
			var column := VBoxContainer.new()
			column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			var label := RichTextLabel.new()
			label.custom_minimum_size = Vector2(0,72)
			label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			label.selection_enabled = true
			label.text = "%s · %d bytes · SHA256 %s" % [side,int(entry["file"][side+"_bytes"]),entry["file"][side+"_sha256"]]
			label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			column.add_child(label)
			if entry["file"]["path"].ends_with(".png"):
				var raw: PackedByteArray = entry[side+"_raw"]
				# Do not decode untrusted preimages until PNG dimensions are bounded.
				var texture := preload("publication_bytes.gd").png_texture(raw)
				if texture != null:
					var picture := TextureRect.new()
					picture.name = "PublishedImage"+side.capitalize()
					picture.custom_minimum_size = Vector2(0,128)
					picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
					picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
					picture.texture_filter = Control.TEXTURE_FILTER_NEAREST
					picture.texture = texture
					column.add_child(picture)
			var editor := TextEdit.new()
			editor.editable = false
			T.style_input(editor)
			editor.text = entry[side]
			editor.size_flags_vertical = Control.SIZE_EXPAND_FILL
			column.add_child(editor)
			split.add_child(column)
	Ui.style_dialog(dialog,box)
	dialog.confirmed.connect(func():
		if can_confirm:
			if _unchanged(context): await _decide(plan,true,after_save)
			else: workspace._answer({"ok":false,"kind":"stale_plan","message":"Модель, подключение или разрешение проверки изменились. Подготовьте новый план и полный preview; запись не выполнена."})
		dialog.queue_free())
	dialog.canceled.connect(func():
		if can_confirm: await _decide(plan,false)
		dialog.queue_free())
	workspace.add_child(dialog)
	dialog.popup_centered(popup_size)

func _decide(plan: Dictionary, approved: bool, after_save: Callable = Callable()) -> void:
	if workspace._working: return
	workspace._working = true
	var answer: Dictionary = await workspace.client.command("publish_confirm",{
		"plan_id":plan["plan_id"],"digest":plan["digest"],"approved":approved})
	workspace._working = false
	if not workspace._answer(answer): return
	await workspace.refresh()
	var receipt: Dictionary = answer["result"]["receipt"]
	if approved and receipt["state"] == "COMMITTED": files_changed.emit(plan["files"].map(func(f): return f["path"]))
	workspace.status.text = "Файловая транзакция: %s · %s. Квитанции и отдельный rollback доступны в «Записи / откат»." % [
		receipt["state"],receipt.get("entry_id",plan["plan_id"])]
	if approved and receipt["state"] == "COMMITTED":
		for file in plan["files"]:
			if file["path"].begins_with("res://model_previews/"):
				workspace.status.text += " Просмотр (открыть сцену и F6): " + file["path"]
	if approved and receipt["state"] == "COMMITTED" and after_save.is_valid(): await after_save.call()

func show_records() -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	workspace._working = true
	var answer: Dictionary = await workspace.client.command("publish_list")
	workspace._working = false
	if not workspace._answer(answer): return
	var plans: Array = answer["result"]["items"]
	if plans.is_empty(): workspace.status.text = "У этой модели пока нет файловых планов."; return
	var dialog := AcceptDialog.new()
	dialog.title = "Файловые планы и восстановление"
	var box := VBoxContainer.new()
	var choices := Ui.choice(box,[])
	for plan in plans: choices.add_item(plan["state"] + " · " + plan["plan_id"])
	var preview := Button.new()
	preview.text = "Полный preview PREPARED / переподготовка старой сессии"
	T.style_button(preview)
	preview.pressed.connect(func():
		var plan: Dictionary = plans[choices.selected]
		if plan["state"] != "PREPARED": workspace.status.text = "Решение доступно только для PREPARED."; return
		dialog.hide(); dialog.queue_free(); await show_preview(plan))
	box.add_child(preview)
	var rollback := Button.new()
	rollback.text = "Откатить COMMITTED — отдельное подтверждение"
	T.style_button(rollback)
	rollback.pressed.connect(func():
		var plan: Dictionary = plans[choices.selected]
		if plan["state"] != "COMMITTED": workspace.status.text = "Для этого плана нет завершённой записи."; return
		dialog.hide(); dialog.queue_free(); _confirm_rollback(plan))
	box.add_child(rollback)
	Ui.style_dialog(dialog,box)
	dialog.confirmed.connect(dialog.queue_free)
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	Ui.popup(dialog,Vector2i(680,240))

func _confirm_rollback(plan: Dictionary) -> void:
	var dialog := ConfirmationDialog.new()
	dialog.title = "Откат записанных файлов"
	dialog.dialog_text = "Восстановить точные предыдущие байты плана %s?\nПри последующей чужой правке будет конфликт, без force.\nГеометрия рабочего документа не отменяется." % plan["plan_id"]
	T.style_dialog(dialog)
	dialog.confirmed.connect(func():
		workspace._working = true
		var answer: Dictionary = await workspace.client.command("publish_rollback",{"plan_id":plan["plan_id"],"digest":plan["digest"]})
		workspace._working = false
		if workspace._answer(answer):
			await workspace.refresh()
			files_changed.emit(plan["files"].map(func(f): return f["path"]))
			workspace.status.text = "Файловый rollback завершён. Рабочая геометрия сохранена."
		dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	dialog.popup_centered()
