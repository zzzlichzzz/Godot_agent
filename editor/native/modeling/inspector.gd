@tool
extends VBoxContainer
signal operations_requested(operations: Array)
signal texture_open_requested(path: String)
signal texture_assign_requested
signal topology_requested(component: String, offset: int)
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")
var _row: Dictionary = {}
var _materials: Dictionary = {}
var _material_id := ""
var _expanded: Dictionary = {"Трансформация":true, "Геометрия":true}
var _uv_face := "front/-Z"
var _topology_component := "vertices"
var _topology_offset := 0
var _topology_total := 0
var _topology_list: VBoxContainer
var _topology_status: Label
var _topology_choice: OptionButton
var _selected_component_id := ""

func display(row: Dictionary, materials: Dictionary) -> void:
	for node in get_children():
		remove_child(node)
		node.queue_free()
	add_theme_constant_override("separation", T.px(8))
	var same_element: bool = _row.get("id", "") == row.get("id", "")
	_row = row.duplicate(true)
	_materials = materials
	if row.get("type", "") == "mesh":
		var indexed_materials: Array = row.get("material_ids", [])
		if not same_element or not indexed_materials.has(_material_id):
			_material_id = indexed_materials[0] if not indexed_materials.is_empty() else ""
	else:
		_material_id = row.get("material", "") if row.get("material") is String else ""
	if row.is_empty():
		var empty := Ui.column(Ui.panel(self))
		Ui.label(empty, "Ничего не выбрано")
		Ui.label(empty, "Выберите деталь в дереве или прямо на модели. Здесь появятся её размеры, положение и материал.", true)
		return
	_identity()
	if row["locked"]:
		var locked := Ui.column(Ui.panel(self, "hint"))
		Ui.label(locked, "Деталь заблокирована", true)
		Ui.label(locked, "Для редактирования разблокируйте деталь или её родителя.")
		if row["type"] == "mesh": _topology_section()
		Ui.button(locked, "Разблокировать", func(): _change({"locked":false}), "accent")
		return
	if row["type"] == "mesh": _topology_section()
	var transform := _section("Трансформация")
	_vector(transform, "Положение, м", row["position"], func(v): _change({"position":v}))
	if row["type"] == "box":
		_vector(_section("Геометрия"), "Размеры, м", row["geometry"]["size"],
			func(v): _change({"geometry":{"size":v}}), 0.00001)
	elif row["type"] == "cylinder":
		var geometry := _section("Геометрия")
		var radius := _scalar(geometry, "Радиус, м", row["geometry"]["radius"],0.00001)
		var height := _scalar(geometry, "Высота, м", row["geometry"]["height"],0.00001)
		var segments := _scalar(geometry, "Сегменты", row["geometry"]["segments"],3,128,1)
		Ui.button(geometry, "Применить геометрию", func(): _change({"geometry":{
			"radius":radius.value,"height":height.value,"segments":int(segments.value)}}), "accent")
	_vector(_section("Повернуть на…"), "Локальные углы, °", [0,0,0], func(v): _transform("rotate",v))
	_vector(_section("Масштабировать в…"), "Локальные коэффициенты", [1,1,1], func(v): _transform("scale",v),0.00001)
	if row["type"] != "group": _material(_section("Материал"))
	var advanced := _section("Pivot и матрица")
	Ui.label(advanced, "Локальный pivot, м. Геометрия остаётся на месте.", true)
	_vector(advanced, "Pivot", row["pivot"], func(v):
		operations_requested.emit([{"op":"pivot","id":_row["id"],"value":v}]))
	Ui.label(advanced, "Basis · столбцы X / Y / Z", true)
	for axis in 3:
		var values: Array = row["basis"].slice(axis*3,axis*3+3)
		Ui.label(advanced, "%s  [%s, %s, %s]" % [["X","Y","Z"][axis],values[0],values[1],values[2]], true)
	var state := Ui.flow(Ui.panel(self))
	Ui.button(state, "Скрыть" if row["visible"] else "Показать",
		func(): _change({"visible":not _row["visible"]}))
	Ui.button(state, "Заблокировать", func(): _change({"locked":true}))

func _identity() -> void:
	var box := Ui.column(Ui.panel(self))
	var type_name: String = {"box":"Параллелепипед", "cylinder":"Цилиндр", "group":"Группа"}.get(_row["type"],_row["type"])
	var type_label := Ui.label(box, type_name, true)
	type_label.tooltip_text = "Постоянный ID: " + _row["id"]
	var line := HBoxContainer.new()
	box.add_child(line)
	var name_edit := LineEdit.new()
	name_edit.text = _row["name"]
	name_edit.max_length = 256
	name_edit.expand_to_text_length = false
	name_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name_edit.tooltip_text = "Имя детали. ID при переименовании сохраняется."
	T.style_input(name_edit)
	line.add_child(name_edit)
	name_edit.text_submitted.connect(func(value): _change({"name":value}))
	Ui.icon_button(line, "Переименовать", ["Rename", "Edit"], func(): _change({"name":name_edit.text}))

func _topology_section() -> void:
	var panel := _section("Исходная топология")
	Ui.label(panel, "Стабильные ID вершин, граней и UV-углов. Читается не более 100 строк за страницу.", true)
	var line := HBoxContainer.new()
	line.add_theme_constant_override("separation", T.px(4))
	panel.add_child(line)
	_topology_choice = Ui.choice(line, ["Вершины", "Грани", "UV-углы"])
	_topology_choice.custom_minimum_size.x = T.px(120)
	_topology_choice.select(["vertices", "faces", "corners"].find(_topology_component))
	_topology_choice.item_selected.connect(func(index):
		_topology_component = ["vertices", "faces", "corners"][index]
		_topology_offset = 0
		topology_requested.emit(_topology_component, _topology_offset))
	Ui.button(line, "Прочитать", func():
		_topology_offset = 0
		topology_requested.emit(_topology_component, _topology_offset))
	_topology_status = Ui.label(panel, "Нажмите «Прочитать», чтобы получить страницу.", true)
	var pages := HBoxContainer.new()
	panel.add_child(pages)
	Ui.button(pages, "←", func():
		_topology_offset = maxi(0, _topology_offset - 100)
		topology_requested.emit(_topology_component, _topology_offset))
	Ui.button(pages, "→", func():
		if _topology_offset + 100 < _topology_total:
			_topology_offset += 100
			topology_requested.emit(_topology_component, _topology_offset))
	_topology_list = Ui.column(panel, 4)

func focus_topology(component: String, selected_id: String) -> void:
	if component not in ["vertices", "faces", "corners"]: return
	_topology_component = component
	_topology_offset = 0
	_selected_component_id = selected_id
	if _topology_choice != null:
		_topology_choice.select(["vertices", "faces", "corners"].find(component))
	topology_requested.emit(component, 0)

func show_topology(component: String, items: Array, total: int, offset: int, selected_id: String = "") -> void:
	if component != _topology_component or _topology_list == null: return
	_topology_offset = offset
	_topology_total = total
	_topology_status.text = "%s · строки %d–%d из %d%s" % [
		{"vertices":"Вершины", "faces":"Грани", "corners":"UV-углы"}.get(component, component),
		offset + 1 if not items.is_empty() else 0, offset + items.size(), total,
		(" · выбран ID " + (selected_id if not selected_id.is_empty() else _selected_component_id)) \
		if not (selected_id if not selected_id.is_empty() else _selected_component_id).is_empty() else ""]
	for node in _topology_list.get_children():
		_topology_list.remove_child(node)
		node.queue_free()
	if items.is_empty():
		Ui.label(_topology_list, "На этой странице нет элементов.", true)
		return
	for item in items:
		if component == "vertices":
			_vertex_row(item)
		elif component == "corners":
			_corner_row(item)
		else:
			var label := Ui.label(_topology_list,
				"%s · %d углов · материал %s · UV-остров %s" % [item.id, item.corner_ids.size(), item.material, item.uv_island], true)
			label.tooltip_text = "Стабильный ID грани: %s\nУглы: %s" % [item.id, ", ".join(item.corner_ids)]

func _vertex_row(item: Dictionary) -> void:
	var row := VBoxContainer.new()
	_topology_list.add_child(row)
	Ui.label(row, item.id, true).tooltip_text = "Стабильный ID вершины"
	var fields := HBoxContainer.new()
	row.add_child(fields)
	var inputs: Array[SpinBox] = []
	for axis in 3:
		var value := Ui.number(fields, item.position[axis], -1000000, 1000000, .001)
		value.tooltip_text = ["X", "Y", "Z"][axis]
		inputs.append(value)
	Ui.button(row, "Применить вершину",
		Callable(self, "_apply_vertex").bind(_row.id, str(item.id), inputs))

func _corner_row(item: Dictionary) -> void:
	var row := VBoxContainer.new()
	_topology_list.add_child(row)
	var label := Ui.label(row, "%s · грань %s · вершина %s" % [item.id, item.face_id, item.vertex_id], true)
	label.tooltip_text = "UV сохраняется у угла грани, а не у общей вершины."
	var fields := HBoxContainer.new()
	row.add_child(fields)
	var inputs: Array[SpinBox] = []
	for axis in 2:
		var value := Ui.number(fields, item.uv[axis], -1000000, 1000000, .001)
		value.tooltip_text = ["U", "V"][axis]
		inputs.append(value)
	Ui.button(row, "Применить UV",
		Callable(self, "_apply_corner_uv").bind(_row.id, str(item.id), inputs))

func _apply_vertex(element_id: String, vertex_id: String, inputs: Array) -> void:
	operations_requested.emit([{"op":"mesh_vertex_set", "id":element_id,
		"vertex_id":vertex_id, "position":[inputs[0].value, inputs[1].value, inputs[2].value]}])

func _apply_corner_uv(element_id: String, corner_id: String, inputs: Array) -> void:
	operations_requested.emit([{"op":"mesh_corner_uv_set", "id":element_id,
		"corner_id":corner_id, "uv":[inputs[0].value, inputs[1].value]}])

func _section(title: String) -> VBoxContainer:
	var box := Ui.column(Ui.panel(self), 6)
	var heading := Button.new()
	heading.text = title
	heading.alignment = HORIZONTAL_ALIGNMENT_LEFT
	heading.toggle_mode = true
	heading.button_pressed = _expanded.get(title, false)
	heading.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	T.style_button(heading, "dim")
	box.add_child(heading)
	var content := Ui.column(box, 6)
	content.visible = heading.button_pressed
	heading.icon = T.icon("GuiTreeArrowDown" if content.visible else "GuiTreeArrowRight")
	heading.toggled.connect(func(open):
		_expanded[title] = open
		content.visible = open
		heading.icon = T.icon("GuiTreeArrowDown" if open else "GuiTreeArrowRight"))
	return content

func _material(parent: Control) -> void:
	var ids: Array = _materials.keys()
	if _row.type == "mesh": ids = _row.get("material_ids", [])
	if ids.is_empty():
		Ui.label(parent, "Материалы недоступны. Обновите модель и повторите.", true)
		return
	var names: Array = []
	for id in ids: names.append(_materials[id]["name"])
	var choice := Ui.choice(parent, names)
	choice.select(ids.find(_material_id))
	choice.tooltip_text = str(_materials.get(_material_id,{}).get("name","Материал грани"))
	var details := Ui.column(parent)
	if _row.type == "mesh":
		choice.name = "MeshMaterial"
		Ui.label(parent, "Выберите материал граней. Изменения общего материала затронут все использующие его грани и детали.", true)
		choice.item_selected.connect(func(index):
			_material_id = ids[index]
			choice.tooltip_text = str(_materials[_material_id]["name"])
			for node in details.get_children():
				details.remove_child(node)
				node.queue_free()
			_material_controls(details, _material_id))
	else:
		Ui.button(parent, "Назначить материал", func():
			if choice.selected >= 0: _change({"material":ids[choice.selected]}))
	_material_controls(details, _material_id)

func _material_controls(parent: Control, material_id: String) -> void:
	var current: Dictionary = _materials.get(material_id,{})
	var rgba: Array = current.get("color",[0.6,0.6,0.6,1])
	Ui.label(parent, "Цвет", true)
	var color := ColorPickerButton.new()
	color.name = "MaterialColor"
	color.color = Color(rgba[0],rgba[1],rgba[2],rgba[3])
	color.custom_minimum_size.y = T.px(28)
	parent.add_child(color)
	var metallic := _scalar(parent,"Металличность",current.get("metallic",0),0,1,0.01)
	var roughness := _scalar(parent,"Шероховатость",current.get("roughness",0.7),0,1,0.01)
	var shared := Ui.button(parent,"Изменить общий материал",func():
		operations_requested.emit([{"op":"material_set","id":material_id,"changes":{
			"color":[color.color.r,color.color.g,color.color.b,color.color.a],
			"metallic":metallic.value,"roughness":roughness.value}}]), "accent")
	shared.tooltip_text = "Изменится материал всех деталей, которые его используют."
	if _row.type != "mesh":
		Ui.button(parent,"Новый для этой детали",func():
			var id := "mat_" + Crypto.new().generate_random_bytes(8).hex_encode()
			var copied := {"id":id,"name":"Материал",
				"color":[color.color.r,color.color.g,color.color.b,color.color.a],"metallic":metallic.value,
				"roughness":roughness.value}
			if current.has("texture"): copied["texture"] = current.texture.duplicate(true) if current.texture is Dictionary else null
			operations_requested.emit([{"op":"material_add","material":copied},
				{"op":"set","id":_row["id"],"changes":{"material":id}}]))
	Ui.label(parent,"Пиксельная текстура · UV граней",true)
	Ui.button(parent,"Назначить PNG…",func(): texture_assign_requested.emit())
	var binding = current.get("texture")
	if binding is Dictionary:
		Ui.label(parent,str(binding.path),true)
		Ui.button(parent,"Открыть в графике",func(): texture_open_requested.emit(str(binding.get("source") if binding.get("source") != null else binding.path)))
		Ui.button(parent,"Убрать у общего материала",func(): operations_requested.emit([{"op":"material_texture","id":material_id,"texture":null}]))
		if _row.type == "mesh":
			Ui.label(parent,"UV заданы у углов mesh; текстура использует их без автоматической развёртки и пересчёта в метры.",true)
		else:
			Ui.label(parent,"UV: физическая плитка · по умолчанию 1×1 м" if binding.get("uv_mode","legacy") == "meter_tile" else "UV: совместимая прежняя развёртка",true)
			_uv_controls(parent,binding)

func texture_material_id() -> String:
	if _row.get("type", "") == "mesh" and not _row.get("material_ids", []).has(_material_id): return ""
	return _material_id if _materials.has(_material_id) else ""

func _uv_controls(parent: Control, binding: Dictionary) -> void:
	Ui.label(parent,"UV сохраняются в общем материале: изменятся одноимённые локальные грани всех его деталей. Для отдельной детали сначала «Новый для этой детали» — PNG и UV скопируются.",true)
	if binding.get("uv_mode","legacy") != "meter_tile":
		Ui.label(parent,"Прежняя развёртка не меняется при загрузке. Явный переход ниже изменит вид этого материала на плитку 1×1 м и включит повтор. Другие материалы сохранят UV. Доступен Undo.",true)
		var migrate := Ui.button(parent,"Перевести этот материал в плитку 1×1 м",func(): _uv_apply({}),"accent")
		migrate.name = "UVMigrate"
		migrate.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		migrate.tooltip_text = migrate.text
		return
	Ui.label(parent,"Размер PNG не меняет метры/плитку. Меньше размер плитки — больше повторов. Поворот и зеркала относятся к UV, не к общему PNG.",true)
	var faces: Array = ["front/-Z","back/+Z","left/-X","right/+X","top/+Y","bottom/-Y"]
	if _row.type == "cylinder":
		faces = ["top/+Y","bottom/-Y"]
		for i in int(_row.geometry.segments): faces.append("side/%d" % i)
	if not faces.has(_uv_face): _uv_face = faces[0]
	Ui.label(parent,"Локальная грань · не мировая ось",true)
	var choice := Ui.choice(parent,faces)
	choice.name = "UVFace"
	choice.select(faces.find(_uv_face))
	var host := Ui.column(parent)
	_uv_rule(host,binding,_uv_face)
	choice.item_selected.connect(func(index):
		_uv_face = faces[index]
		for node in host.get_children():
			host.remove_child(node)
			node.queue_free()
		_uv_rule(host,binding,_uv_face))

func _uv_rule(parent: Control, binding: Dictionary, face: String) -> void:
	var saved: Dictionary = binding.get("uv_faces",{}).get(face,{"rotation":0,"flip_u":false,"flip_v":false,"tile_m":[1,1]})
	Ui.label(parent,"Поворот UV, ° · 90°: (U,V) → (−V,U)",true)
	var rotation := Ui.choice(parent,["0°","90°","180°","270°"])
	rotation.name = "UVRotation"
	rotation.select(int(saved.rotation)/90)
	var flips: Array[CheckBox] = []
	for axis in ["U","V"]:
		var flip := CheckBox.new()
		flip.name = "UVFlip" + axis
		flip.text = "Зеркало " + axis + " после поворота"
		flip.button_pressed = saved["flip_" + axis.to_lower()]
		parent.add_child(flip)
		flips.append(flip)
	var tile_u := _uv_tile(parent,"U · м/плитку после поворота",saved.tile_m[0])
	tile_u.name = "UVTileU"
	var tile_v := _uv_tile(parent,"V · м/плитку после поворота",saved.tile_m[1])
	tile_v.name = "UVTileV"
	var apply := Ui.button(parent,"Применить UV грани к общему материалу",func():
		tile_u.apply()
		tile_v.apply()
		var faces: Dictionary = binding.get("uv_faces",{}).duplicate(true)
		faces[face] = {"rotation":rotation.selected*90,"flip_u":flips[0].button_pressed,
			"flip_v":flips[1].button_pressed,"tile_m":[tile_u.value,tile_v.value]}
		_uv_apply(faces),"accent")
	apply.name = "UVApply"
	apply.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	apply.tooltip_text = apply.text
	var reset := Ui.button(parent,"Сбросить только эту грань · 1×1 м",func():
		var faces: Dictionary = binding.get("uv_faces",{}).duplicate(true)
		faces.erase(face)
		_uv_apply(faces))
	reset.name = "UVReset"
	reset.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	reset.tooltip_text = reset.text

func _uv_tile(parent: Control, title: String, value: float) -> SpinBox:
	# Arrow increments are independent of the allowed values: no .01 lattice.
	var spin := _scalar(parent,title,value,.01,1000000,0)
	spin.custom_arrow_step = .01
	var line := spin.get_line_edit()
	var state := {"value":value,"edited":false}
	var show_value := func():
		if is_instance_valid(spin) and not state.edited:
			line.text = JSON.stringify(spin.value,"",false,true)
	var submitted := func():
		state.edited = false
		show_value.call()
	line.text_changed.connect(func(_text): state.edited = true)
	spin.value_changed.connect(func(current):
		# Native focus/Enter reparses even untouched text, sometimes losing an ULP.
		# Genuine typing and arrow/value changes still commit through the SpinBox.
		var reparsed := JSON.stringify(state.value,"",false,true).to_float()
		if not state.edited and current in [line.text.to_float(),reparsed]:
			spin.set_value_no_signal(state.value)
		else:
			state.value = current
		state.edited = false
		show_value.call_deferred())
	line.gui_input.connect(func(event):
		if not event is InputEventKey or not event.pressed: return
		# LineEdit can defer text_changed until after a same-frame Apply click.
		if (event.unicode >= 32 and not (event.ctrl_pressed or event.meta_pressed)) \
				or event.keycode in [KEY_BACKSPACE,KEY_DELETE] or event.is_action("ui_paste") or event.is_action("ui_cut"):
			state.edited = true
		if event.keycode in [KEY_UP,KEY_DOWN]:
			spin.value += spin.custom_arrow_step * (1 if event.keycode == KEY_UP else -1)
			line.accept_event())
	# Native focus formatting also rounds; restore an honest full-precision field.
	line.focus_entered.connect(show_value,CONNECT_DEFERRED)
	line.focus_exited.connect(submitted,CONNECT_DEFERRED)
	line.text_submitted.connect(func(_text): submitted.call_deferred())
	show_value.call()
	return spin

func _uv_apply(faces: Dictionary) -> void:
	operations_requested.emit([{"op":"material_uv","id":_row.material,"uv_mode":"meter_tile","faces":faces}])

func _change(changes: Dictionary) -> void:
	operations_requested.emit([{"op":"set","id":_row["id"],"changes":changes}])

func _transform(kind: String, value: Array) -> void:
	operations_requested.emit([{"op":"transform","ids":[_row["id"]],"kind":kind,"space":"local","value":value}])

func _vector(parent: Control, title: String, values: Array, apply: Callable, minimum: float = -1000000) -> void:
	Ui.label(parent,title,true)
	var line := BoxContainer.new()
	line.add_theme_constant_override("separation", T.px(4))
	parent.add_child(line)
	var inputs: Array[SpinBox] = []
	var lanes: Array[BoxContainer] = []
	for axis in 3:
		var box := BoxContainer.new()
		box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.add_theme_constant_override("separation", T.px(4))
		line.add_child(box)
		lanes.append(box)
		var axis_label := Ui.label(box,["X","Y","Z"][axis],true)
		axis_label.autowrap_mode = TextServer.AUTOWRAP_OFF
		axis_label.size_flags_horizontal = Control.SIZE_FILL
		axis_label.custom_minimum_size.x = T.px(14)
		var input := Ui.number(box,values[axis],minimum)
		input.tooltip_text = "%s · %s" % [title,["X","Y","Z"][axis]]
		inputs.append(input)
	var fit := func():
		var inline_minimum := float(line.get_theme_constant("separation") * 2)
		for input in inputs:
			inline_minimum += maxf(input.get_combined_minimum_size().x, T.px(14))
		var stacked := line.size.x < inline_minimum
		line.vertical = stacked
		for lane in lanes: lane.vertical = not stacked
	line.resized.connect(fit, CONNECT_DEFERRED)
	fit.call_deferred()
	var commit := Ui.button(parent,"Применить",func(): apply.call([inputs[0].value,inputs[1].value,inputs[2].value]),"accent")
	commit.size_flags_horizontal = Control.SIZE_SHRINK_END

func _scalar(parent: Control, title: String, value: float, minimum: float,
		maximum: float = 1000000, step: float = 0.001) -> SpinBox:
	Ui.label(parent,title,true)
	return Ui.number(parent,value,minimum,maximum,step)
