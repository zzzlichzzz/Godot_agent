@tool
extends VBoxContainer
## Animation timeline controller. The server remains authoritative for all edits.

const Ui = preload("../modeling/ui.gd")
const T = preload("../agent_theme.gd")
var chat_source: Callable
var publication: Node = null
var mcp: Node
var client: Node
var canvas: Control
var frames: ItemList
var status: Label
var play_button: Button
var onion_button: CheckButton
var color: ColorPickerButton
var frame_name: LineEdit
var duration: SpinBox
var _syncing := false
var _document: Dictionary = {}
var _composites: Array = []
var _state: Dictionary = {}
var _working := false
var _playing := false
var _elapsed := 0.0

func _ready() -> void:
	name = "GodotAgentAnimation"
	size_flags_horizontal = Control.SIZE_EXPAND_FILL
	size_flags_vertical = Control.SIZE_EXPAND_FILL
	client = preload("animation_client.gd").new()
	add_child(client)
	publication = preload("animation_publication.gd").new()
	publication.workspace = self
	add_child(publication)
	mcp = preload("animation_mcp.gd").new()
	mcp.workspace = self
	add_child(mcp)
	_build_ui()
	client.busy_changed.connect(func(_busy): _block_canvas())
	set_process(false)

func _build_ui() -> void:
	var menu := Ui.flow(self)
	Ui.button(menu, "Новая анимация 32×32", new_animation, "primary")
	Ui.button(menu, "Обновить", refresh)
	Ui.button(menu, "MCP / разрешить…", mcp.open)
	Ui.button(menu, "Отозвать MCP", mcp.revoke)
	var port := Ui.number(menu, client.local_port, 1024, 65535, 1)
	port.tooltip_text = "Локальный порт сервера этого проекта"
	port.value_changed.connect(func(value):
		mcp.cancel()
		client.local_port = int(value))
	Ui.button(menu, "+ Пустой кадр", add_frame)
	Ui.button(menu, "− Кадр", delete_frame)
	Ui.button(menu, "+ Копия кадра", duplicate_frame)
	Ui.button(menu, "Undo", func(): history("undo"))
	Ui.button(menu, "Redo", func(): history("redo"))
	Ui.button(menu, "Сохранить и экспортировать…", publication.choose_save)
	Ui.button(menu, "Записи / откат…", publication.show_records)
	publication.add_toggle(menu)
	play_button = Ui.button(menu, "▶ Воспроизвести", toggle_playback)
	onion_button = CheckButton.new(); onion_button.text = "Onion skin"; menu.add_child(onion_button)
	onion_button.toggled.connect(func(value):
		if canvas != null:
			canvas.onion_skin = value
			canvas.queue_redraw())
	var tools := Ui.flow(self)
	var tool := Ui.choice(tools, ["Кисть", "Ластик", "Заливка", "Линия", "Прямоугольник", "Эллипс", "Выделение", "Пипетка"])
	var tool_ids := ["paint", "erase", "fill", "line", "rectangle", "ellipse", "select", "pick"]
	tool.item_selected.connect(func(index): canvas.cancel_gesture(); canvas.tool = tool_ids[index])
	color = ColorPickerButton.new(); color.color = Color8(24, 116, 232); tools.add_child(color)
	color.color_changed.connect(func(value): canvas.ink = value)
	frame_name = LineEdit.new(); frame_name.placeholder_text = "Имя кадра"; frame_name.max_length = 160; tools.add_child(frame_name)
	duration = Ui.number(tools, 100, 20, 2000, 1); duration.suffix = " ms"
	Ui.button(tools, "Свойства кадра", set_frame_properties)
	Ui.button(tools, "← Кадр", func(): await move_frame(-1))
	Ui.button(tools, "Кадр →", func(): await move_frame(1))
	var split := HSplitContainer.new(); split.size_flags_vertical = Control.SIZE_EXPAND_FILL; add_child(split)
	canvas = preload("animation_canvas.gd").new(); split.add_child(canvas)
	canvas.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	canvas.ink = color.color
	canvas.operation_requested.connect(edit_frame)
	canvas.history_requested.connect(history)
	canvas.color_picked.connect(func(value): color.color = value; canvas.ink = value)
	canvas.tool_changed.connect(func(value): tool.select(tool_ids.find(value)))
	frames = ItemList.new(); frames.custom_minimum_size.x = T.px(220); frames.allow_reselect = true
	frames.item_selected.connect(func(index):
		if _working: return
		stop_playback()
		_select_frame(index))
	split.add_child(frames)
	status = Ui.label(Ui.panel(self, "hint"), "Создайте анимацию или подключите AI/MCP. Кадры и длительности хранятся на сервере.", true)
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART

func selected_chat_id() -> String:
	return str(chat_source.call()) if chat_source.is_valid() else "manual"

func _select_frame(index: int) -> void:
	if _document.is_empty() or index < 0 or index >= _document["frames"].size(): return
	canvas.select_frame(index)
	frames.select(index)
	_sync_frame_properties()
	_update_status()

func _answer(answer: Dictionary) -> bool:
	if not answer.get("ok", false):
		status.text = str(answer.get("message", "Ошибка animation server. Изменение не применено."))
		return false
	return true

func new_animation() -> void:
	if _working: return
	_working = true
	var answer: Dictionary = await client.command("new", {"request_id": client.request_id(),
		"chat_id": selected_chat_id(), "name": "Sonic animation", "width": 32, "height": 32})
	_working = false
	if _answer(answer): await refresh()

func refresh() -> void:
	if _working or client.identity.is_empty(): return
	stop_playback()
	_working = true
	_block_canvas()
	var state_answer: Dictionary = await client.command("state")
	if not _answer(state_answer): _working = false; _block_canvas(); return
	var answer: Dictionary = await client.command("read")
	if not _answer(answer): _working = false; _block_canvas(); return
	if int(state_answer["result"].get("revision", -1)) != int(answer["result"].get("revision", -2)):
		status.text = "Анимация изменилась во время чтения. Повторите обновление."
		_working = false
		_block_canvas()
		return
	_state = state_answer["result"]
	_document = answer["result"]["document"]
	_composites = answer["result"]["composites"]
	canvas.display_frames(_document, _composites)
	frames.clear()
	for index in _document["frames"].size():
		var frame: Dictionary = _document["frames"][index]
		frames.add_item("%02d  %s  · %d ms" % [index + 1, frame["name"], frame["duration_ms"]])
	if frames.item_count > 0:
		_select_frame(clampi(canvas.current_frame, 0, frames.item_count - 1))
	_working = false
	_block_canvas()

func _block_canvas() -> void:
	if canvas != null: canvas.blocked = _working or _playing or client.busy

func _sync_frame_properties() -> void:
	if _document.is_empty(): return
	var frame: Dictionary = _document["frames"][canvas.current_frame]
	frame_name.text = frame["name"]
	duration.value = frame["duration_ms"]

func _update_status() -> void:
	if _document.is_empty(): return
	var index: int = canvas.current_frame
	status.text = "%s · %d×%d · r%d · кадр %d/%d · %d ms%s" % [_document["name"], _document["width"], _document["height"],
		_document["revision"], index + 1, _document["frames"].size(),
		_document["frames"][index]["duration_ms"], " · воспроизведение" if _playing else ""]

func duplicate_frame() -> void:
	if _working or _document.is_empty(): return
	var frame: Dictionary = _document["frames"][canvas.current_frame]
	await _batch([{"op":"frame_duplicate", "frame":frame["id"],
		"id":"frame_%s" % client.request_id().trim_prefix("ui_"), "name":frame["name"] + " copy"}])

func delete_frame() -> void:
	if _working or _document.is_empty() or _document["frames"].size() <= 1: return
	await _batch([{"op":"frame_delete", "frame":_document["frames"][canvas.current_frame]["id"]}])

func _batch(operations: Array) -> void:
	if _working: return
	stop_playback()
	_working = true
	_block_canvas()
	var answer: Dictionary = await client.command("batch", {"operations":operations})
	_working = false
	if _answer(answer): await refresh()
	_block_canvas()

func edit_frame(operation: Dictionary) -> void:
	if _working or _playing or _document.is_empty(): return
	await _batch([{"op":"frame_edit", "frame":_document["frames"][canvas.current_frame]["id"], "operations":[operation]}])

func add_frame() -> void:
	if _working or _document.is_empty(): return
	await _batch([{"op":"frame_add", "id":"frame_" + client.request_id().trim_prefix("ui_"), "name":"Кадр", "duration_ms":100}])

func move_frame(offset: int) -> void:
	if _working or _document.is_empty(): return
	var index: int = canvas.current_frame
	var target: int = clampi(index + offset, 0, _document["frames"].size() - 1)
	if target == index: return
	await _batch([{"op":"frame_move", "frame":_document["frames"][index]["id"], "index":target}])
	_select_frame(target)

func set_frame_properties() -> void:
	if _working or _document.is_empty(): return
	await _batch([{"op":"frame_set", "frame":_document["frames"][canvas.current_frame]["id"],
		"changes":{"name":frame_name.text, "duration_ms":int(duration.value)}}])

func history(action: String) -> void:
	if _working or client.identity.is_empty(): return
	stop_playback()
	_working = true
	_block_canvas()
	var answer: Dictionary = await client.command(action)
	_working = false
	if _answer(answer): await refresh()
	_block_canvas()

func toggle_playback() -> void:
	if _working or _document.is_empty(): return
	_playing = not _playing
	_elapsed = 0.0
	play_button.text = "■ Стоп" if _playing else "▶ Воспроизвести"
	set_process(_playing)
	canvas.cancel_gesture()
	_block_canvas()
	_update_status()

func stop_playback() -> void:
	if _playing: toggle_playback()

func _process(delta: float) -> void:
	if not _playing or _document.is_empty(): return
	_elapsed += delta * 1000.0
	if _document["loop"]:
		var cycle := 0.0
		for frame in _document["frames"]: cycle += float(frame["duration_ms"])
		_elapsed = fmod(_elapsed, cycle)
	while _elapsed >= float(_document["frames"][canvas.current_frame]["duration_ms"]):
		_elapsed -= float(_document["frames"][canvas.current_frame]["duration_ms"])
		var next: int = canvas.current_frame + 1
		if next >= _document["frames"].size():
			if not _document["loop"]: toggle_playback(); return
			next = 0
		_select_frame(next)
