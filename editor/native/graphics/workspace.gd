@tool
extends VBoxContainer
signal texture_requested
## Graphics UI/controller. The server owns every committed pixel and history transition.
signal resources_changed(paths: Array)
const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var chat_source: Callable
var client: Node
var canvas: Control
var publication: Node
var generator: Node
var ai: Node
var mcp: Node
var actions: RefCounted
var layout: RefCounted
var status: Label
var layers: ItemList
var color: ColorPickerButton
var layer_name: LineEdit
var opacity: SpinBox
var layer_visible: CheckBox
var palette: HFlowContainer
var mini_preview: TextureRect
var port_selector: SpinBox
var sessions: OptionButton
var _working := false
var _state: Dictionary = {}
var _document: Dictionary = {}
var _selection: Array = [] # Shared file-dialog presentation contract.
var _layer := ""
var _syncing := false

func _ready() -> void:
	name = "GodotAgentGraphics"
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	var client_script = load("res://addons/godot_agent/editor/native/graphics/client.gd") as Script
	var reload_error := ERR_CANT_OPEN
	# An editor update can leave the derived script invalid after its base recovers.
	# Retry only that invalid cached script; never reload a working client or its base.
	if client_script != null and not client_script.can_instantiate(): reload_error = client_script.reload(true)
	if client_script == null or not client_script.can_instantiate():
		status = Ui.label(self,"Графика недоступна: не удалось загрузить editor/native/graphics/client.gd (код %s). Исправьте ошибку скрипта в журнале и повторно включите плагин. Моделирование остаётся доступным." % reload_error)
		push_error(status.text)
		return
	client = client_script.new(); add_child(client)
	generator = preload("generator.gd").new(); add_child(generator)
	publication = preload("publication.gd").new(); publication.workspace = self; add_child(publication)
	publication.files_changed.connect(func(paths): resources_changed.emit(paths))
	actions = preload("actions.gd").new(); actions.screen = self
	ai = preload("ai.gd").new(); ai.workspace = self; add_child(ai)
	mcp = preload("mcp.gd").new(); mcp.workspace = self; add_child(mcp)
	layout = preload("layout.gd").new(); layout.build(self)
	client.busy_changed.connect(func(value): canvas.blocked = value or _working or ai.running)
	canvas.operation_requested.connect(func(operation): await edit([operation]))
	canvas.color_picked.connect(func(value): color.color = value; canvas.ink = value)
	canvas.pointer_changed.connect(func(pixel):
		if not _document.is_empty(): status.text = "%s · %d × %d px · X %d / Y %d · %.0f%%" % [_document["name"],_document["width"],_document["height"],pixel.x,pixel.y,canvas.zoom*100])

func selected_chat_id() -> String:
	return str(chat_source.call()) if chat_source.is_valid() else ""

func _answer(answer: Dictionary) -> bool:
	if not answer.get("ok",false):
		status.text = str(answer.get("message","Ошибка сервера. Рабочий рисунок не заменён."))
		return false
	return true

func edit(operations: Array) -> void:
	if _working or client.identity.is_empty(): return
	_working = true; canvas.blocked = true
	var answer: Dictionary = await client.command("batch",{"operations":operations})
	_working = false
	if _answer(answer): await refresh()
	canvas.blocked = false

func refresh() -> void:
	if _working or client.identity.is_empty(): return
	_working = true; canvas.blocked = true
	var current: Dictionary = await client.command("state")
	if not _answer(current): _working = false; canvas.blocked = false; return
	var pixels: Dictionary = await client.command("read")
	if not _answer(pixels): _working = false; canvas.blocked = false; return
	if int(current["result"]["revision"]) != int(pixels["result"]["revision"]):
		status.text = "Рисунок изменился во время чтения. Повторите обновление."
		_working = false; canvas.blocked = false; return
	_state = current["result"]
	_document = pixels["result"]["document"]
	client.revision = int(_state["revision"])
	canvas.display(_document,pixels["result"]["composite"])
	_syncing = true
	layers.clear()
	var chosen := -1
	for index in range(_document["layers"].size()-1,-1,-1):
		var item: Dictionary = _document["layers"][index]
		layers.add_item(("◉ " if item["visible"] else "○ ") + ("◇ " if item["kind"] == "shader" else "") + str(item["name"]))
		layers.set_item_metadata(layers.item_count-1,item["id"])
		layers.set_item_tooltip(layers.item_count-1,"%s · %s\n%s" % [item["name"],item["kind"],item["id"]])
		if item["id"] == _layer: chosen = layers.item_count-1
	if chosen < 0: chosen = 0
	layers.select(chosen)
	_syncing = false
	select_layer(chosen)
	for child in palette.get_children(): palette.remove_child(child); child.queue_free()
	for rgba in _document["palette"]:
		var swatch := Color8(int(rgba[0]),int(rgba[1]),int(rgba[2]),int(rgba[3]))
		var button := Ui.button(palette,"",func(): color.color = swatch; canvas.ink = swatch)
		button.custom_minimum_size = Vector2(T.px(24),T.px(24))
		button.modulate = swatch
		button.tooltip_text = "#"+swatch.to_html()
	mini_preview.texture = canvas._texture
	status.text = "%s · %d × %d px · r%d%s · 1 жест = 1 Undo" % [_state["name"],_state["width"],_state["height"],_state["revision"]," · не сохранено" if _state["dirty"] else ""]
	_working = false; canvas.blocked = false

func select_layer(index: int) -> void:
	if _syncing or index < 0 or index >= layers.item_count: return
	canvas.cancel_gesture()
	_layer = str(layers.get_item_metadata(index)); canvas.layer_id = _layer
	var item := selected_layer()
	layer_name.text = str(item["name"])
	opacity.value = int(item["opacity"])
	layer_visible.button_pressed = item["visible"]

func selected_layer() -> Dictionary:
	for item in _document.get("layers",[]):
		if item["id"] == _layer: return item
	return {}

func history(action: String) -> void:
	if _working or client.identity.is_empty(): return
	_working = true
	var answer: Dictionary = await client.command(action)
	_working = false
	if _answer(answer): await refresh()

func load_path(path: String) -> void:
	if _working: return
	_working = true
	var action := "import_png" if path.ends_with(".png") else "open"
	var answer: Dictionary = await client.command(action,{"path":path,"chat_id":"manual","request_id":client.request_id()})
	_working = false
	if _answer(answer): await refresh()

func recover() -> void:
	if _working: return
	var answer: Dictionary = await client.command("list")
	if not _answer(answer): return
	sessions.clear()
	for item in answer["result"]["items"]:
		sessions.add_item(str(item["name"])+(" · не сохранено" if item["dirty"] else ""))
		sessions.set_item_metadata(sessions.item_count-1,item)
	status.text = "Выберите черновик и нажмите «Восстановить». Файлы игры не изменяются."

func reopen_selected() -> void:
	if _working or sessions.selected < 0: return
	var item: Dictionary = sessions.get_item_metadata(sessions.selected)
	client.identity = item["identity"].duplicate(true); client.revision = int(item["revision"])
	var answer: Dictionary = await client.command("reopen")
	if _answer(answer): await refresh()
