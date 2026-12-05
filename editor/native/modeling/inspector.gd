@tool
extends VBoxContainer
signal operations_requested(operations: Array)
signal texture_open_requested(path: String)
signal texture_assign_requested
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")
var _row: Dictionary = {}
var _materials: Dictionary = {}
var _expanded: Dictionary = {"Трансформация":true, "Геометрия":true}

func display(row: Dictionary, materials: Dictionary) -> void:
	for node in get_children():
		remove_child(node)
		node.queue_free()
	add_theme_constant_override("separation", T.px(8))
	_row = row.duplicate(true)
	_materials = materials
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
		Ui.button(locked, "Разблокировать", func(): _change({"locked":false}), "accent")
		return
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
	if ids.is_empty():
		Ui.label(parent, "Материалы недоступны.", true)
		return
	var names: Array = []
	for id in ids: names.append(_materials[id]["name"])
	var choice := Ui.choice(parent, names)
	choice.select(ids.find(_row["material"]))
	choice.tooltip_text = str(_materials.get(_row["material"],{}).get("name","Материал детали"))
	Ui.button(parent, "Назначить материал", func():
		if choice.selected >= 0: _change({"material":ids[choice.selected]}))
	var current: Dictionary = _materials.get(_row["material"],{})
	var rgba: Array = current.get("color",[0.6,0.6,0.6,1])
	Ui.label(parent, "Цвет", true)
	var color := ColorPickerButton.new()
	color.color = Color(rgba[0],rgba[1],rgba[2],rgba[3])
	color.custom_minimum_size.y = T.px(28)
	parent.add_child(color)
	var metallic := _scalar(parent,"Металличность",current.get("metallic",0),0,1,0.01)
	var roughness := _scalar(parent,"Шероховатость",current.get("roughness",0.7),0,1,0.01)
	var shared := Ui.button(parent,"Изменить общий материал",func():
		operations_requested.emit([{"op":"material_set","id":_row["material"],"changes":{
			"color":[color.color.r,color.color.g,color.color.b,color.color.a],
			"metallic":metallic.value,"roughness":roughness.value}}]), "accent")
	shared.tooltip_text = "Изменится материал всех деталей, которые его используют."
	Ui.button(parent,"Новый для этой детали",func():
		var id := "mat_" + Crypto.new().generate_random_bytes(8).hex_encode()
		operations_requested.emit([{"op":"material_add","material":{"id":id,"name":"Материал",
			"color":[color.color.r,color.color.g,color.color.b,color.color.a],"metallic":metallic.value,
			"roughness":roughness.value}}, {"op":"set","id":_row["id"],"changes":{"material":id}}]))
	Ui.label(parent,"Пиксельная текстура · UV граней",true)
	Ui.button(parent,"Назначить PNG…",func(): texture_assign_requested.emit())
	var binding = current.get("texture")
	if binding is Dictionary:
		Ui.label(parent,str(binding.path),true)
		Ui.label(parent,"UV: плитка 1×1 м" if binding.get("uv_mode","legacy") == "meter_tile" else "UV: совместимая прежняя развёртка",true)
		Ui.button(parent,"Открыть в графике",func(): texture_open_requested.emit(str(binding.get("source") if binding.get("source") != null else binding.path)))
		Ui.button(parent,"Убрать у общего материала",func(): operations_requested.emit([{"op":"material_texture","id":_row.material,"texture":null}]))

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
