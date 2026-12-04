@tool
extends Node
## Full immutable file preview. This UI never writes game files or runs a model reply.
var workspace: Control
const MAX_FILE := 4 * 1024 * 1024
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func choose_save(after_save: Callable = Callable()) -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	_path_dialog("Сохранить исходник и экспортировать сцену",workspace._state.get("source_path",""),
		func(path): await prepare(path,after_save))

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
	note.text = "Путь внутри текущей игры, res://…/имя.gamodel.json.\nОткрытие не импортирует правки .tscn обратно в исходник.\nТекущий черновик останется доступным в восстановлении."
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(note)
	var input := LineEdit.new()
	input.text = previous if not previous.is_empty() else "res://models/model/model.gamodel.json"
	T.style_input(input)
	box.add_child(input)
	Ui.style_dialog(dialog,box)
	dialog.confirmed.connect(func(): callback.call(input.text.strip_edges()); dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	Ui.popup(dialog,Vector2i(680,220))
	input.grab_focus()

func prepare(path: String, after_save: Callable = Callable()) -> void:
	if workspace._working or workspace.client.identity.is_empty(): return
	workspace._working = true
	workspace.status.text = "Подготовка одной транзакции source + scene. Игра пока не изменяется…"
	var answer: Dictionary = await workspace.client.command("publish_prepare",{"path":path})
	workspace._working = false
	if workspace._answer(answer): await show_preview(answer["result"],after_save)

func _read_bytes(plan: Dictionary, file: Dictionary, side: String) -> Dictionary:
	var raw := PackedByteArray()
	var total := int(file[side + "_bytes"])
	if total < 0 or total > MAX_FILE:
		workspace.status.text = "Preview превышает существующий файловый лимит. Подтверждение недоступно."
		return {"ok":false}
	var offset := 0
	while true:
		var answer: Dictionary = await workspace.client.command("publish_preview",{
			"plan_id":plan["plan_id"],"digest":plan["digest"],"path":file["path"],
			"side":side,"offset":offset,"limit":32768})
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
	var text := raw.get_string_from_utf8()
	if text.to_utf8_buffer() == raw: return text
	return "Бинарный preimage; полные байты в HEX:\n" + raw.hex_encode()

func show_preview(plan: Dictionary, after_save: Callable = Callable()) -> void:
	if workspace._working: return
	workspace._working = true
	workspace.status.text = "Загрузка полного before/after; разрешение записи ещё не дано…"
	var contents: Array = []
	for file in plan["files"]:
		var before := await _read_bytes(plan,file,"before")
		var after := await _read_bytes(plan,file,"after")
		if not before.get("ok",false) or not after.get("ok",false):
			workspace._working = false
			return
		contents.append({"before":_text(before["bytes"]),"after":_text(after["bytes"]),"file":file})
	workspace._working = false
	var dialog := ConfirmationDialog.new()
	dialog.title = "Полный preview файловой транзакции"
	dialog.ok_button_text = "Подтвердить запись обоих файлов"
	dialog.cancel_button_text = "Отказаться — не писать игру"
	var available: Vector2i = workspace.get_window().size
	var popup_size := Vector2i(clampi(available.x-80,320,1120),clampi(available.y-80,300,760))
	var box := VBoxContainer.new()
	var note := RichTextLabel.new()
	note.custom_minimum_size = Vector2(0,128)
	note.selection_enabled = true
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	note.text = "Plan: %s\nDigest: %s\nКаталоги: %s\nВсе before/after загружены целиком. Ручные правки .tscn будут заменены; обратно в исходник они не переносятся. Undo геометрии не откатывает эти файлы." % [
		plan["plan_id"],plan["digest"],str(plan["directories"])]
	box.add_child(note)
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
			var editor := TextEdit.new()
			editor.editable = false
			T.style_input(editor)
			editor.text = entry[side]
			editor.size_flags_vertical = Control.SIZE_EXPAND_FILL
			column.add_child(editor)
			split.add_child(column)
	Ui.style_dialog(dialog,box)
	dialog.confirmed.connect(func(): await _decide(plan,true,after_save); dialog.queue_free())
	dialog.canceled.connect(func(): await _decide(plan,false); dialog.queue_free())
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
	workspace.status.text = "Файловая транзакция: %s · %s. Квитанции и отдельный rollback доступны в «Записи / откат»." % [
		receipt["state"],receipt.get("entry_id",plan["plan_id"])]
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
	preview.text = "Полный preview / решение для PREPARED"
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
			workspace.status.text = "Файловый rollback завершён. Рабочая геометрия сохранена."
		dialog.queue_free())
	dialog.canceled.connect(dialog.queue_free)
	workspace.add_child(dialog)
	dialog.popup_centered()
