@tool
extends VBoxContainer
## Native main screen. Durable authority and geometry remain on the shared server.
signal action_completed(answer: Dictionary)
var client: Node
var viewport: SubViewportContainer
var inspector: VBoxContainer
var tree: Tree
var status: Label
var sessions: OptionButton
var port_selector: SpinBox
var actions: Node
var publication: Node
var safety: Node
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
	safety = load(_directory.path_join("safety.gd")).new()
	safety.workspace = self
	add_child(safety)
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
	ai.attach_budget_label()
	mcp.attach_budget_label()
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
		if not answer.get("ok",false): return answer
		if int(answer["result"]["revision"]) != revision:
			return _failure("stale_plan","Ревизия изменилась во время чтения. Нажмите Обновить.","refresh")
		rows.append_array(answer["result"]["items"])
		if answer["result"]["next_offset"] == null: break
		offset = int(answer["result"]["next_offset"])
	return {"ok":true,"items":rows}

func _failure(kind: String, message: String, phase: String) -> Dictionary:
	return {"ok":false,"kind":kind,"message":message,"phase":phase}

func _complete(answer: Dictionary, applied: bool = false) -> Dictionary:
	var result := answer.duplicate(true)
	result["applied"] = applied
	result["revision"] = client.revision
	if not result.has("phase"): result["phase"] = "ready" if result.get("ok",false) else "edit"
	if not _answer(result) and applied:
		status.text = "Изменение применено, но вид/выделение не готовы. Не повторяйте изменение; Модель → Подключение и черновики… → Обновить / подключиться. " + status.text
	action_completed.emit(result)
	return result

func refresh() -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь завершения текущей операции, включая обновление и выделение.","refresh"))
	if client.identity.is_empty(): return _complete(_failure("not_found","Сначала создайте или откройте модель.","refresh"))
	_working = true
	var answer := await _refresh_locked()
	_working = false
	return _complete(answer)

func _refresh_locked() -> Dictionary:
	# The caller owns _working until the inspector and placement selection are ready.
	status.text = "Чтение подтверждённой ревизии…"
	var answer: Dictionary = await client.command("state")
	if not answer.get("ok",false): answer["phase"] = "refresh"; return answer
	var state: Dictionary = answer["result"]
	var target_revision := int(state["summary"]["revision"])
	var rows := await _pages("elements",["id","type","name","parent","order","position","basis","pivot","material","visible","locked"],target_revision)
	if not rows.get("ok",false): rows["phase"] = "refresh"; return rows
	var primitive_ids: Array = []
	for row in rows["items"]:
		if row["type"] != "group" and row["type"] != "mesh": primitive_ids.append(row["id"])
	var by_id: Dictionary = {}
	for offset in range(0,primitive_ids.size(),100):
		var geometry: Dictionary = await client.command("read",{"query":{
			"view":"elements", "ids":primitive_ids.slice(offset,offset+100), "fields":["id","geometry"],
			"offset":0, "limit":100}})
		if not geometry.get("ok",false): geometry["phase"] = "refresh"; return geometry
		if int(geometry.get("result",{}).get("revision",-1)) != target_revision:
			return _failure("stale_plan","Ревизия геометрии изменилась. Нажмите Обновить.","refresh")
		for item in geometry["result"]["items"]: by_id[item["id"]] = item["geometry"]
	for row in rows["items"]:
		if by_id.has(row["id"]): row["geometry"] = by_id[row["id"]]
	var mats := await _pages("materials",["id","name","color","metallic","roughness","texture"],target_revision)
	if not mats.get("ok",false): mats["phase"] = "refresh"; return mats
	var ids: Array = []
	var all_meshes: Array = []
	for row in rows["items"]:
		if row["type"] != "group": ids.append(row["id"])
	for offset in range(0,ids.size(),10):
		var meshes: Dictionary = await client.command("meshes",{"ids":ids.slice(offset,offset+10)})
		if not meshes.get("ok",false): meshes["phase"] = "refresh"; return meshes
		if int(meshes.get("result",{}).get("revision",-1)) != target_revision:
			return _failure("stale_plan","Ревизия геометрии изменилась. Нажмите Обновить.","refresh")
		all_meshes.append_array(meshes["result"]["meshes"])
	var mesh_materials: Dictionary = {}
	for mesh in all_meshes:
		if not mesh.has("surfaces"): continue
		var material_ids: Array = []
		for surface in mesh["surfaces"]:
			var material_id = surface.get("material")
			if material_id is String and not material_id.is_empty() and not material_ids.has(material_id):
				material_ids.append(material_id)
		mesh_materials[mesh["id"]] = material_ids
	_elements.clear(); _materials.clear()
	for row in rows["items"]:
		if mesh_materials.has(row["id"]): row["material_ids"] = mesh_materials[row["id"]]
		_elements[row["id"]] = row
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
	var selection := await _selection_locked()
	if not selection.get("ok",false): return selection
	status.text = "%s · ревизия %d · %d деталей · %d треугольников%s. %s" % [
		state["summary"]["name"],client.revision,state["summary"]["parts"],state["summary"]["triangles"]," · НЕ СОХРАНЕНО" if state["dirty"] else "",
		"Доступно локальное восстановление." if state.get("source_path","").is_empty() else "Исходник: " + state["source_path"]]
	return {"ok":true,"phase":"ready"}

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

func _tree_selection() -> Dictionary:
	if _building: return {}
	if _working: return _complete(_failure("unavailable","Дождитесь текущей операции перед изменением выделения.","selection"))
	_selection.clear()
	var item := tree.get_next_selected(null)
	while item != null:
		_selection.append(item.get_metadata(0))
		item = tree.get_next_selected(item)
	return await _show_selection()

func _viewport_selection(id: String) -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь текущей операции перед изменением выделения.","selection"))
	_selection = [id]
	_build_tree()
	return await _show_selection()

func _viewport_component_selection(id: String, face_id: String, _corner_ids: Array) -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь текущей операции перед изменением выделения.","selection"))
	if not _elements.has(id) or _elements[id].get("type") != "mesh":
		return _complete(_failure("not_found","Исходная грань детали недоступна. Нажмите Обновить.","selection"))
	_selection = [id]
	_build_tree()
	var answer := await _show_selection()
	if answer.get("ok",false): inspector.focus_topology("faces", face_id)
	return answer

func _topology_requested(component: String, offset: int) -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь текущей операции перед чтением топологии.","selection"))
	if _selection.size() != 1 or not _elements.has(_selection[0]) or _elements[_selection[0]].get("type") != "mesh":
		return _complete(_failure("not_found","Выберите одну редактируемую mesh-деталь.","selection"))
	if component not in ["vertices", "faces", "corners"] or offset < 0:
		return _complete(_failure("invalid","Недопустимая страница топологии.","selection"))
	var selected_id: String = _selection[0]
	var expected_revision: int = client.revision
	_working = true
	var answer: Dictionary = await client.command("read", {"query":{
		"view":"topology", "ids":[selected_id], "component":component,
		"offset":offset, "limit":100}})
	if answer.get("ok",false):
		var result: Dictionary = answer["result"]
		if int(result.get("revision",-1)) != expected_revision or client.revision != expected_revision:
			answer = _failure("stale_plan","Ревизия топологии изменилась. Нажмите Обновить.","selection")
		elif _selection.size() != 1 or _selection[0] != selected_id:
			answer = _failure("stale_plan","Выделение изменилось во время чтения топологии.","selection")
		else:
			inspector.show_topology(component,result.get("items",[]),int(result.get("total",0)),offset)
	else:
		answer["phase"] = "selection"
	_working = false
	return _complete(answer)

func _show_selection() -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь текущей операции перед изменением выделения.","selection"))
	_working = true
	var answer := await _selection_locked()
	_working = false
	return _complete(answer)

func _selection_locked() -> Dictionary:
	inspector.display(_elements.get(_selection[0],{}) if not _selection.is_empty() else {},_materials)
	viewport.selection({},false)
	if _selection.size() != 1: return {"ok":true,"phase":"ready"}
	var answer: Dictionary = await client.command("read",{"query":{"view":"placements","ids":_selection}})
	if not answer.get("ok",false): answer["phase"] = "selection"; return answer
	if int(answer["result"]["revision"]) != client.revision:
		return _failure("stale_plan","Ревизия выделения изменилась. Нажмите Обновить.","selection")
	if answer["result"]["items"].size() != 1:
		return _failure("not_found","Выбранная деталь недоступна. Нажмите Обновить.","selection")
	viewport.selection(answer["result"]["items"][0],not _elements[_selection[0]]["locked"])
	return {"ok":true,"phase":"ready"}

func edit(operations: Array) -> Dictionary:
	if _working: return _complete(_failure("unavailable","Дождитесь завершения текущей операции, включая обновление и выделение.","edit"))
	if client.identity.is_empty(): return _complete(_failure("not_found","Сначала создайте или откройте модель.","edit"))
	_working = true
	var answer: Dictionary = await client.command("batch",{"operations":operations})
	viewport.cancel_preview()
	var applied: bool = answer.get("ok",false)
	if applied: answer = await _refresh_locked()
	_working = false
	return _complete(answer,applied)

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
