@tool
extends VBoxContainer
signal operations_requested(operations: Array)
var _row: Dictionary = {}
var _materials: Dictionary = {}

func display(row: Dictionary, materials: Dictionary) -> void:
	for node in get_children(): node.queue_free()
	_row = row.duplicate(true)
	_materials = materials
	if row.is_empty():
		_label("Выберите деталь в дереве или viewport.\nMMB — орбита, Shift+MMB — панорама, колесо — масштаб.")
		return
	_label("%s · %s" % [row["type"],row["id"]])
	var name_edit := LineEdit.new()
	name_edit.text = row["name"]
	name_edit.max_length = 256
	name_edit.tooltip_text = "Имя — данные, не команда. ID при переименовании сохраняется."
	add_child(name_edit)
	name_edit.text_submitted.connect(func(value): _change({"name":value}))
	_button("Переименовать",func(): _change({"name":name_edit.text}))
	if row["locked"]:
		_label("Заблокировано. Разблокируйте деталь/родителя перед изменением.")
		_button("Разблокировать",func(): _change({"locked":false}))
		return
	_vector("Положение (локальное, м)",row["position"],func(v): _change({"position":v}))
	_vector("Pivot (локальный, м; форма остаётся на месте)",row["pivot"],func(v):
		operations_requested.emit([{"op":"pivot","id":_row["id"],"value":v}]))
	_label("Basis: столбцы X / Y / Z\n%s\n%s\n%s" % [row["basis"].slice(0,3),row["basis"].slice(3,6),row["basis"].slice(6,9)])
	_vector("Повернуть НА (локальные градусы X/Y/Z)",[0,0,0],func(v): _transform("rotate",v))
	_vector("Масштабировать В (локальные коэффициенты)",[1,1,1],func(v): _transform("scale",v),.00001)
	if row["type"] == "box":
		_vector("Размер box (м)",row["geometry"]["size"],func(v): _change({"geometry":{"size":v}}),.00001)
	elif row["type"] == "cylinder":
		_label("Цилиндр: радиус / высота / сегменты (3–128)")
		var radius := _number(row["geometry"]["radius"],.00001)
		var height := _number(row["geometry"]["height"],.00001)
		var segments := _number(row["geometry"]["segments"],3,128,1)
		_button("Применить геометрию",func(): _change({"geometry":{"radius":radius.value,
			"height":height.value,"segments":int(segments.value)}}))
	if row["type"] != "group": _material()
	_button("Скрыть" if row["visible"] else "Показать",func(): _change({"visible":not _row["visible"]}))
	_button("Заблокировать",func(): _change({"locked":true}))

func _material() -> void:
	_label("Материал детали")
	var choice := OptionButton.new()
	var ids: Array = _materials.keys()
	for id in ids:
		choice.add_item(_materials[id]["name"])
	choice.select(ids.find(_row["material"]))
	add_child(choice)
	_button("Назначить",func(): _change({"material":ids[choice.selected]}))
	var current: Dictionary = _materials.get(_row["material"],{})
	var rgba: Array = current.get("color",[.6,.6,.6,1])
	var color := ColorPickerButton.new()
	color.color = Color(rgba[0],rgba[1],rgba[2],rgba[3])
	add_child(color)
	_label("Metallic / roughness (0–1)")
	var metallic := _number(current.get("metallic",0),0,1,.01)
	var roughness := _number(current.get("roughness",.7),0,1,.01)
	_button("Изменить общий материал",func(): operations_requested.emit([{"op":"material_set",
		"id":_row["material"],"changes":{"color":[color.color.r,color.color.g,color.color.b,color.color.a],
		"metallic":metallic.value,"roughness":roughness.value}}]))
	_button("Новый материал для детали",func():
		var id := "mat_" + Crypto.new().generate_random_bytes(8).hex_encode()
		operations_requested.emit([{"op":"material_add","material":{"id":id,"name":"Материал",
			"color":[color.color.r,color.color.g,color.color.b,color.color.a],"metallic":metallic.value,
			"roughness":roughness.value}}, {"op":"set","id":_row["id"],"changes":{"material":id}}]))

func _change(changes: Dictionary) -> void:
	operations_requested.emit([{"op":"set","id":_row["id"],"changes":changes}])

func _transform(kind: String, value: Array) -> void:
	operations_requested.emit([{"op":"transform","ids":[_row["id"]],"kind":kind,"space":"local","value":value}])

func _vector(title: String, values: Array, apply: Callable, minimum: float = -1000000) -> void:
	_label(title)
	var line := HBoxContainer.new()
	add_child(line)
	var inputs: Array[SpinBox] = []
	for value in values:
		var input := SpinBox.new()
		input.min_value = minimum
		input.max_value = 1000000
		input.step = .001
		input.allow_lesser = false
		input.value = value
		input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		line.add_child(input)
		inputs.append(input)
	_button("Применить",func(): apply.call([inputs[0].value,inputs[1].value,inputs[2].value]))

func _number(value: float, minimum: float, maximum: float = 1000000, step: float = .001) -> SpinBox:
	var spin := SpinBox.new()
	spin.min_value = minimum
	spin.max_value = maximum
	spin.step = step
	spin.value = value
	add_child(spin)
	return spin

func _label(text: String) -> void:
	var label := Label.new()
	label.text = text
	label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(label)

func _button(text: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	add_child(button)
