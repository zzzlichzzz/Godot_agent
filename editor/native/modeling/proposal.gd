@tool
extends Node
## Read-only revision-bound local views. No pixels leave this process.
signal decided(approved: bool)
var workspace: Control
var client: Node
var dialog: ConfirmationDialog
var viewport: SubViewportContainer
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func show_draft(state: Dictionary, origin: String = "ai") -> void:
	var id: String = state["draft_id"]
	var revision := int(state["summary"]["revision"])
	var elements: Array = await _pages(id,revision,"elements")
	var materials: Array = await _pages(id,revision,"materials")
	if elements.is_empty() and int(state["summary"]["elements"]) != 0: return
	var mats: Dictionary = {}
	for row in materials: mats[row["id"]] = row
	var ids: Array = []
	var all_meshes: Array = []
	for row in elements:
		if row["type"] != "group": ids.append(row["id"])
	for offset in range(0,ids.size(),10):
		var response: Dictionary = await client.command("draft_meshes",{"draft_id":id,"ids":ids.slice(offset,offset+10)})
		if not workspace._answer(response) or int(response["result"]["revision"]) != revision: return
		all_meshes.append_array(response["result"]["meshes"])
	dialog = ConfirmationDialog.new()
	dialog.title = ("Ручной ремонт · локальный просмотр · ревизия %d" if origin=="safety_repair" else "AI-черновик · локальный просмотр · ревизия %d") % revision
	dialog.ok_button_text = "Принять одним undo (не сохранять файлы)"
	dialog.cancel_button_text = "Отклонить draft"
	add_child(dialog)
	var box := VBoxContainer.new()
	var note := RichTextLabel.new()
	note.custom_minimum_size = Vector2(0,T.px(80))
	note.text = "Рабочая модель не изменена. %s\n%s" % ["КОНФЛИКТ: base revision устарела." if state["stale"] else "Принятие и сохранение файлов — разные действия.",JSON.stringify(state["diagnostics"])]
	box.add_child(note)
	if origin=="safety_repair":
		var notice := Ui.label(box,"Только предложение ремонта: рабочая модель ещё не изменена. Принятие — один Undo и новая проверка всей модели; рендер Godot не подтверждён. Файлы не записываются.")
		notice.name="SafetyRepairNotice"
	var views := Ui.flow(box)
	viewport = load(get_script().resource_path.get_base_dir().path_join("viewport.gd")).new()
	viewport.custom_minimum_size = Vector2(T.px(240),T.px(240))
	box.add_child(viewport)
	for name in ["Изометрия","Спереди","Сбоку","Сверху"]:
		var button := Button.new()
		button.text = name
		T.style_button(button)
		views.add_child(button)
		button.pressed.connect(func(): viewport.projection(name))
	dialog.get_ok_button().disabled = state["stale"] or state["status"] != "open"
	dialog.confirmed.connect(func(): decided.emit(true))
	dialog.canceled.connect(func(): decided.emit(false))
	Ui.style_dialog(dialog,box)
	Ui.popup(dialog,Vector2i(860,650))
	# The viewport is nested in an off-tree dialog body until style_dialog.
	# Wait for its _ready setup before creating meshes or fitting the camera.
	if not viewport.is_node_ready(): await viewport.ready
	await get_tree().process_frame
	if not is_instance_valid(viewport) or viewport.parts==null or viewport.camera==null:
		return
	viewport.add_meshes(all_meshes,mats,{})
	viewport.fit(state["summary"]["bounds"])

func _pages(id: String,revision: int,view: String) -> Array:
	var rows: Array = []
	var offset := 0
	while true:
		var response: Dictionary = await client.command("draft_read",{"draft_id":id,
			"query":{"view":view,"offset":offset,"limit":100}})
		if not workspace._answer(response) or int(response["result"]["revision"]) != revision: return []
		rows.append_array(response["result"]["items"])
		if response["result"]["next_offset"] == null: return rows
		offset = int(response["result"]["next_offset"])
	return rows
