@tool
extends Node
## Forms collect explicit parameters, not an alternative geometry implementation.
signal operations_requested(operations: Array)
const Ui = preload("ui.gd")
const T = preload("../agent_theme.gd")

func show_form(kind: String, ids: Array, elements: Dictionary) -> void:
	if ids.is_empty(): return
	var dialog := ConfirmationDialog.new()
	dialog.title = {"mirror":"Симметрия","align":"Выравнивание","repeat":"Повторение"}.get(kind,kind)
	dialog.ok_button_text = "Применить одной операцией"
	var form := VBoxContainer.new()
	form.add_theme_constant_override("separation", T.px(8))
	var frame := LineEdit.new()
	frame.text = "world"
	frame.placeholder_text = "world или ID группы"
	T.style_input(frame)
	_label(form,"Система координат: world или ID неподвижной группы")
	form.add_child(frame)
	var plane := VBoxContainer.new()
	form.add_child(plane)
	plane.visible = kind != "repeat"
	_label(plane,"Ось и положение плоскости (м)" if kind == "mirror" else "Ось и смещение (м)")
	var axis := _choice(plane,["x","y","z"])
	var number := _number(plane,0,-1000000,1000000,.001)
	var copy := CheckBox.new()
	copy.text = "Создать копию (симметрия)"
	copy.button_pressed = true
	form.add_child(copy)
	copy.visible = kind == "mirror"
	var repeating := VBoxContainer.new()
	form.add_child(repeating)
	repeating.visible = kind == "repeat"
	_label(repeating,"Число ДОПОЛНИТЕЛЬНЫХ копий и шаг X/Y/Z (м)")
	var count := _number(repeating,1,1,999,1)
	var vector: Array[SpinBox] = []
	for index in 3:
		_label(repeating,["X","Y","Z"][index])
		vector.append(_number(repeating,1 if index == 0 else 0,-1000000,1000000,.001))
	var aligning := VBoxContainer.new()
	form.add_child(aligning)
	aligning.visible = kind == "align"
	var target := Ui.choice(aligning,[])
	var targets: Array = []
	for id in elements:
		if id not in ids:
			target.add_item(elements[id]["name"] + " · " + id)
			targets.append(id)
	_label(aligning,"Цель, сторона выбранного / сторона цели, ориентация")
	aligning.move_child(target,aligning.get_child_count()-1)
	var source_side := _choice(aligning,["min","center","max"])
	var target_side := _choice(aligning,["min","center","max"])
	var orientation := _choice(aligning,["preserve","match"])
	if kind == "align" and targets.is_empty():
		_label(aligning,"Нужна другая деталь или группа для выравнивания.")
		dialog.get_ok_button().disabled = true
	dialog.confirmed.connect(func():
		var operation: Dictionary = {"op":kind,"ids":ids.duplicate(),"space":frame.text}
		if kind == "mirror":
			operation.merge({"axis":axis.get_item_text(axis.selected),"plane":number.value,"copy":copy.button_pressed})
		elif kind == "repeat":
			operation.merge({"count":int(count.value),"step":[vector[0].value,vector[1].value,vector[2].value]})
		else:
			if targets.is_empty(): return
			operation.merge({"target":targets[target.selected],"axis":axis.get_item_text(axis.selected),
				"source_side":source_side.get_item_text(source_side.selected),"target_side":target_side.get_item_text(target_side.selected),
				"offset":number.value,"orientation":orientation.get_item_text(orientation.selected)})
		operations_requested.emit([operation]))
	dialog.confirmed.connect(dialog.queue_free)
	dialog.canceled.connect(dialog.queue_free)
	Ui.style_dialog(dialog,form)
	add_child(dialog)
	Ui.popup(dialog,Vector2i(420,460))

func _number(parent: Control, value: float, minimum: float, maximum: float, step: float) -> SpinBox:
	return Ui.number(parent,value,minimum,maximum,step)

func _choice(parent: Control, options: Array) -> OptionButton:
	return Ui.choice(parent,options)

func _label(parent: Control, value: String) -> void:
	Ui.label(parent,value,true)
