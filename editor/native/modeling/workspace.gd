@tool
extends VBoxContainer
## Native main screen. Durable authority and geometry remain on the shared server.
var client: Node
var viewport: SubViewportContainer
var inspector: VBoxContainer
var tree: Tree
var status: Label
var sessions: OptionButton
var port_selector: SpinBox
var actions: Node
var publication: Node
var ai: Node
var mcp: Node
var consent: Node
var chat_source: Callable
var _elements: Dictionary = {}
var _materials: Dictionary = {}
var _selection: Array = []
var _recoverable: Array = []
var _working := false
var _building := false
var _state: Dictionary = {}
var _directory: String
var _layout: RefCounted

func _ready() -> void:
	_directory = get_script().resource_path.get_base_dir()
	client = load(_directory.path_join("client.gd")).new()
	add_child(client)
	publication = load(_directory.path_join("publication.gd")).new()
	publication.workspace = self
	add_child(publication)
	actions = load(_directory.path_join("actions.gd")).new()
	add_child(actions)
	actions.operations_requested.connect(edit)
	ai = load(_directory.path_join("ai.gd")).new()
	ai.workspace = self
	add_child(ai)
	mcp = load(_directory.path_join("mcp.gd")).new()
	mcp.workspace = self
	add_child(mcp)
	consent = load(_directory.path_join("context_consent.gd")).new()
	consent.workspace = self
	add_child(consent)
	_layout = load(_directory.path_join("layout.gd")).new()
	_layout.build(self)
	tooltip_text = "Изменения подтверждаются общим ядром и сохраняются для восстановления вне игры. Undo геометрии не откатывает файлы."

func _answer(answer: Dictionary) -> bool:
	if answer.get("ok",false): return true
	status.text = "%s: %s %s" % [answer.get("kind","error"),answer.get("message","Ошибка"),answer.get("hint","")]
	return false

func _new() -> void:
	if _working: return
	_working = true
	var answer: Dictionary = await client.command("new",{"request_id":client.request_id(),"chat_id":selected_chat(),"name":"Новая модель"})
	_working = false
	if _answer(answer):
		_selection.clear()
		await refresh()

func selected_chat() -> String:
	var selected: String = str(chat_source.call()) if chat_source.is_valid() else ""
	return selected if not selected.is_empty() else "manual"

func _connect_server() -> void:
	if _working: return
	_working = true
	var answer: Dictionary = await client.command("list")
	if _answer(answer):
		_recoverable = answer["result"]["items"]
		sessions.clear()
		for row in _recoverable:
			sessions.add_item(row["summary"]["name"] + (" *" if row["dirty"] else ""))
		status.text = "Найдено черновиков: %d. Восстановление не записывает файлы игры." % _recoverable.size()
	_working = false
	if not client.identity.is_empty(): await refresh()

func _recover() -> void:
	if _working or sessions.selected < 0 or sessions.selected >= _recoverable.size(): return
	client.identity = _recoverable[sessions.selected]["identity"].duplicate(true)
	client.revision = int(_recoverable[sessions.selected]["summary"]["revision"])
	_working = true
	var answer: Dictionary = await client.command("reopen")
	_working = false
	if _answer(answer): await refresh()

func _pages(view: String, fields: Array, revision: int) -> Dictionary:
	var rows: Array = []
	var offset := 0
	while true:
		var answer: Dictionary = await client.command("read",{"query":{"view":view,"fields":fields,"offset":offset,"limit":100}})
		if not _answer(answer): return {"ok":false}
		if int(answer["result"]["revision"]) != revision:
			return {"ok":false,"conflict":true}
		rows.append_array(answer["result"]["items"])
		if answer["result"]["next_offset"] == null: break
		offset = int(answer["result"]["next_offset"])
	return {"ok":true,"items":rows}

func refresh() -> void:
	if _working or client.identity.is_empty(): return
	_working = true
	status.text = "Чтение подтверждённой ревизии…"
	var answer: Dictionary = await client.command("state")
	if not _answer(answer): _working = false; return
	var state: Dictionary = answer["result"]
	var target_revision := int(state["summary"]["revision"])
	var rows := await _pages("elements",["id","type","name","parent","order","position","basis","pivot","geometry","material","visible","locked"],target_revision)
	var mats := await _pages("materials",["id","name","color","metallic","roughness","texture"],target_revision)
	if not rows.get("ok",false) or not mats.get("ok",false):
		status.text = "Чтение не завершено или ревизия изменилась. Предыдущий вид сохранён; нажмите Обновить."
		_working = false; return
	var ids: Array = []
	var all_meshes: Array = []
	for row in rows["items"]:
		if row["type"] != "group": ids.append(row["id"])
	for offset in range(0,ids.size(),10):
		var meshes: Dictionary = await client.command("meshes",{"ids":ids.slice(offset,offset+10)})
		if not _answer(meshes) or int(meshes.get("result",{}).get("revision",-1)) != target_revision:
			_working = false; return
		all_meshes.append_array(meshes["result"]["meshes"])
	_elements.clear(); _materials.clear()
	for row in rows["items"]: _elements[row["id"]] = row
	for row in mats["items"]: _materials[row["id"]] = row
	_state = state
	client.revision = target_revision
	_selection = _selection.filter(func(id): return _elements.has(id))
	_build_tree()
	var hidden: Dictionary = {}
	for id in _elements:
		var row: Dictionary = _elements[id]
		while not row.is_empty():
			if not row["visible"]: hidden[id] = true; break
			row = _elements.get(row["parent"],{})
	viewport.clear()
	viewport.add_meshes(all_meshes,_materials,hidden)
	_working = false
	status.text = "%s · ревизия %d · %d деталей · %d треугольников%s. %s" % [
		state["summary"]["name"],client.revision,state["summary"]["parts"],state["summary"]["triangles"]," · НЕ СОХРАНЕНО" if state["dirty"] else "",
		"Доступно локальное восстановление." if state.get("source_path","").is_empty() else "Исходник: " + state["source_path"]]
	await _show_selection()

func _build_tree() -> void:
	_building = true
	tree.clear()
	var root := tree.create_item()
	var built: Dictionary = {}
	for id in _elements: _tree_item(id,root,built)
	_building = false

func _tree_item(id: String, root: TreeItem, built: Dictionary) -> TreeItem:
	if built.has(id): return built[id]
	var row: Dictionary = _elements[id]
	var parent: TreeItem = root if row["parent"] == null else _tree_item(row["parent"],root,built)
	var item := tree.create_item(parent)
	built[id] = item
	item.set_text(0,row["name"])
	item.set_metadata(0,id)
	item.set_tooltip_text(0,"%s\nID: %s" % [row["name"],id])
	item.set_editable(0,true)
	for column in [1,2]:
		item.set_cell_mode(column,TreeItem.CELL_MODE_CHECK)
		item.set_editable(column,true)
		item.set_checked(column,row["visible"] if column == 1 else row["locked"])
		item.set_tooltip_text(column,"Видимость детали" if column == 1 else "Блокировка редактирования")
	if id in _selection: item.select(0)
	return item

func _tree_selection() -> void:
	if _building or _working: return
	_selection.clear()
	var item := tree.get_next_selected(null)
	while item != null:
		_selection.append(item.get_metadata(0))
		item = tree.get_next_selected(item)
	await _show_selection()

func _viewport_selection(id: String) -> void:
	if _working: return
	_selection = [id]
	_build_tree()
	await _show_selection()

func _show_selection() -> void:
	inspector.display(_elements.get(_selection[0],{}) if not _selection.is_empty() else {},_materials)
	viewport.selection({},false)
	if _selection.size() != 1 or _working: return
	_working = true
	var answer: Dictionary = await client.command("read",{"query":{"view":"placements","ids":_selection}})
	_working = false
	if _answer(answer) and int(answer["result"]["revision"]) == client.revision:
		viewport.selection(answer["result"]["items"][0],not _elements[_selection[0]]["locked"])

func edit(operations: Array) -> void:
	if _working or client.identity.is_empty(): return
	_working = true
	var answer: Dictionary = await client.command("batch",{"operations":operations})
	_working = false
	viewport.cancel_preview()
	if _answer(answer): await refresh()

func _history(direction: String) -> void:
	if _working or client.identity.is_empty(): return
	_working = true
	var answer: Dictionary = await client.command(direction)
	_working = false
	if _answer(answer): await refresh()

func _for_selection(operation: String) -> void:
	if _selection.is_empty(): status.text = "Сначала выберите детали."; return
	var op := {"op":operation,"ids":_selection.duplicate()}
	if operation == "duplicate": op.merge({"space":"world","offset":[.1,0,0]})
	await edit([op])

func _group() -> void:
	if _selection.is_empty(): await edit([{"op":"add","type":"group"}])
	else: await edit([{"op":"group","ids":_selection.duplicate(),"name":"Группа"}])

func _tree_edit() -> void:
	if _building: return
	var item := tree.get_edited()
	var column := tree.get_edited_column()
	var changes: Dictionary = {}
	changes[["name","visible","locked"][column]] = item.get_text(0) if column == 0 else item.is_checked(column)
	await edit([{"op":"set","id":item.get_metadata(0),"changes":changes}])

func _gizmo_commit(kind: String, axis: int, amount: float) -> void:
	var value := [1.0,1.0,1.0] if kind == "scale" else [0.0,0.0,0.0]
	value[axis] = amount
	await edit([{"op":"transform","ids":_selection.duplicate(),"kind":kind,"space":"world","value":value}])

func _focus() -> void:
	if _working or _selection.is_empty(): return
	var answer: Dictionary = await client.command("read",{"query":{"view":"placements","ids":[_selection[0]]}})
	if _answer(answer): viewport.fit(answer["result"]["items"][0]["bounds"])

func _close() -> void:
	if _working or client.identity.is_empty(): return
	var dialog := ConfirmationDialog.new()
	dialog.dialog_text = "Закрыть текущую модель? Save: полный preview и подтверждение пары файлов. Discard: закрыть без сохранения. Cancel: оставить активной."
	dialog.ok_button_text = "Discard — закрыть без сохранения"
	dialog.cancel_button_text = "Cancel — продолжить редактирование"
	dialog.add_button("Save — сохранить и закрыть",true,"save")
	dialog.custom_action.connect(func(action):
		if action == "save":
			dialog.hide(); dialog.queue_free()
			publication.choose_save(func(): await _finish_close(false)))
	dialog.confirmed.connect(func(): await _finish_close(true))
	dialog.confirmed.connect(dialog.queue_free)
	dialog.canceled.connect(dialog.queue_free)
	add_child(dialog)
	dialog.popup_centered()

func _finish_close(discard: bool) -> void:
	if _working: return
	_working = true
	var answer: Dictionary = await client.command("close",{"discard":discard})
	_working = false
	if _answer(answer):
		client.identity.clear(); _selection.clear(); _elements.clear()
		_build_tree(); viewport.clear(); inspector.display({},{})
		status.text = "Модель закрыта. " + ("Без сохранения в игру." if discard else "Исходник и сцена сохранены.")
