extends SceneTree
## Isolated real widgets, not an editor/HTTP session or a second editor SceneTree.
var inspector: Control
var captured: Array = []
var failures: Array[String] = []
var samples: PackedByteArray

func _initialize() -> void:
	call_deferred("run")

func check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)
		print("UV_PRECISION_FAILURE:",message)

func pair(offset: int) -> Array:
	return [samples.decode_double(offset),samples.decode_double(offset+8)]

func rule(tile: Array) -> Dictionary:
	return {"rotation":0,"flip_u":false,"flip_v":false,"tile_m":tile.duplicate()}

func widget(name: String):
	var node = inspector.find_child(name,true,false)
	assert(node != null,"Missing real UV widget: " + name)
	return node

func display(faces: Dictionary) -> void:
	var texture := {"path":"res://unused.png","source":null,"filter":"nearest",
		"repeat":true,"uv_mode":"meter_tile","uv_faces":faces.duplicate(true)}
	var material := {"id":"default","name":"Default","color":[1,1,1,1],
		"metallic":0,"roughness":1,"texture":texture}
	var row := {"id":"part","name":"Part","type":"box","parent":null,"position":[0,0,0],
		"basis":[1,0,0,0,1,0,0,0,1],"pivot":[0,0,0],"geometry":{"size":[2,1,.5]},
		"material":"default","visible":true,"locked":false,"order":0}
	inspector.display(row,{"default":material})
	for node in inspector.find_children("*","Button",true,false):
		if node.text == "Материал": node.button_pressed = true
	await process_frame
	await process_frame
	check(captured.is_empty(),"Display/face selection must not emit an operation")
	check(texture.uv_faces == faces,"Display must not mutate the binding")

func choose_face(face: String) -> void:
	var choice = widget("UVFace")
	for index in choice.item_count:
		if choice.get_item_text(index) == face:
			choice.select(index)
			choice.item_selected.emit(index)
			await process_frame
			await process_frame
			return
	assert(false,"Missing semantic face: " + face)

func values(expected: Array) -> void:
	for axis in 2:
		var spin = widget("UVTileU" if axis == 0 else "UVTileV")
		check(spin.value == expected[axis],"SpinBox must retain the exact tile value")
		# String.to_float itself loses an ULP for some valid double boundaries.
		check(spin.get_line_edit().text == JSON.stringify(expected[axis],"",false,true),
			"Visible field must represent the retained tile value: " + spin.get_line_edit().text)
		check(spin.min_value == .01 and spin.max_value == 1000000,
			"UV inputs must keep their finite schema bounds")

func key(code: int) -> void:
	var event := InputEventKey.new()
	event.pressed = true
	event.keycode = code
	root.push_input(event)

func type_text(name: String, text: String) -> void:
	var line = widget(name).get_line_edit()
	line.grab_focus()
	line.select_all()
	for character in text:
		var event := InputEventKey.new()
		event.pressed = true
		event.unicode = character.unicode_at(0)
		root.push_input(event)

func edit(name: String, text: String) -> void:
	type_text(name,text)
	key(KEY_ENTER) # Native LineEdit/SpinBox, including real text_changed.
	widget(name).get_line_edit().release_focus()
	await process_frame
	await process_frame

func apply(expected: Dictionary) -> void:
	widget("UVApply").pressed.emit()
	check(captured.size() == 1,"One Apply must emit one batch")
	if captured.size() != 1: return
	check(captured[0] == [{"op":"material_uv","id":"default","uv_mode":"meter_tile",
		"faces":expected}],"Apply must not change unedited density/other faces")
	print("UV_PRECISION_OBSERVATION:",JSON.stringify({"emitted":captured[0],
		"text":[widget("UVTileU").get_line_edit().text,widget("UVTileV").get_line_edit().text]},"",false,true))
	captured.clear()

func run() -> void:
	create_timer(25).timeout.connect(func(): quit(98))
	samples = FileAccess.get_file_as_bytes("res://samples.bin")
	var scenario: String = OS.get_cmdline_user_args()[0]
	var scroll := ScrollContainer.new()
	root.add_child(scroll)
	scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	inspector = load("res://editor/native/modeling/inspector.gd").new()
	scroll.add_child(inspector)
	inspector.operations_requested.connect(func(ops): captured.append(ops.duplicate(true)))
	var original := {"front/-Z":rule(pair(0)),"back/+Z":rule(pair(32))}
	var expected: Dictionary = original.duplicate(true)
	await display(original)
	# Capture the output even on RED, before checking initialized field precision.
	match scenario:
		"rotation", "mirror_u", "mirror_v", "combined":
			if scenario in ["rotation","combined"]:
				widget("UVRotation").select(1)
				expected["front/-Z"].rotation = 90
			if scenario in ["mirror_u","combined"]:
				widget("UVFlipU").button_pressed = true
				expected["front/-Z"].flip_u = true
			if scenario in ["mirror_v","combined"]:
				widget("UVFlipV").button_pressed = true
				expected["front/-Z"].flip_v = true
			await process_frame
			check(captured.is_empty(),"Changing widgets without Apply must not save")
			apply(expected)
			values(pair(0))
		"tile_edit_u", "tile_edit_v", "tile_edit_both":
			if scenario in ["tile_edit_u","tile_edit_both"]:
				await edit("UVTileU","0.0171234567890123")
				expected["front/-Z"].tile_m[0] = pair(16)[0]
			if scenario in ["tile_edit_v","tile_edit_both"]:
				await edit("UVTileV","12345.678901234567")
				expected["front/-Z"].tile_m[1] = pair(16)[1]
			widget("UVRotation").select(3)
			widget("UVFlipV").button_pressed = true
			expected["front/-Z"].rotation = 270
			expected["front/-Z"].flip_v = true
			apply(expected)
			values(expected["front/-Z"].tile_m)
		"face_switch":
			await choose_face("back/+Z")
			values(pair(32))
			await choose_face("front/-Z")
			values(pair(0))
			widget("UVFlipU").button_pressed = true
			expected["front/-Z"].flip_u = true
			apply(expected)
		"arrows":
			widget("UVTileU").get_line_edit().grab_focus()
			key(KEY_UP)
			widget("UVTileU").get_line_edit().release_focus()
			await process_frame
			await process_frame
			expected["front/-Z"].tile_m[0] += .01
			values(expected["front/-Z"].tile_m)
			apply(expected)
		"blur_commit":
			type_text("UVTileU","0.0171234567890123")
			widget("UVApply").grab_focus()
			expected["front/-Z"].tile_m[0] = pair(16)[0]
			apply(expected)
			await process_frame
			await process_frame
			values(expected["front/-Z"].tile_m)
		"near_boundary_edit":
			expected = {"front/-Z":rule(pair(64))}
			await display(expected)
			values(pair(64))
			await edit("UVTileU","0.01")
			await edit("UVTileV","1000000")
			expected["front/-Z"].tile_m = pair(48)
			values(pair(48))
			apply(expected)
		"reset":
			widget("UVReset").pressed.emit()
			expected.erase("front/-Z")
			check(captured == [[{"op":"material_uv","id":"default","uv_mode":"meter_tile",
				"faces":expected}]],"Reset must erase only the selected face")
			captured.clear()
			await display(expected)
			values([1.0,1.0])
			check(widget("UVRotation").selected == 0 and not widget("UVFlipU").button_pressed
				and not widget("UVFlipV").button_pressed,"Reset must display identity")
			await choose_face("back/+Z")
			values(pair(32))
		"identity":
			await display({})
			values([1.0,1.0])
			widget("UVRotation").select(2)
			widget("UVFlipU").button_pressed = true
			expected = {"front/-Z":rule([1.0,1.0])}
			expected["front/-Z"].rotation = 180
			expected["front/-Z"].flip_u = true
			apply(expected)
		"range", "enter_unchanged":
			for offset in range(48,samples.size(),16):
				expected = {"front/-Z":rule(pair(offset))}
				await display(expected)
				values(pair(offset))
				# Merely focusing/blurring a precise value must not parse it into a rounded value.
				for name in ["UVTileU","UVTileV"]:
					widget(name).get_line_edit().grab_focus()
					if scenario == "enter_unchanged": key(KEY_ENTER)
					widget(name).get_line_edit().release_focus()
					await process_frame
					await process_frame
				values(pair(offset))
				apply(expected)
			await edit("UVTileU","0")
			await edit("UVTileV","1000001")
			values([.01,1000000.0])
		_:
			check(false,"Unknown precision scenario: " + scenario)
	inspector.queue_free()
	await process_frame
	scroll.queue_free()
	await process_frame
	if failures.is_empty(): print("MODELING_UV_PRECISION_OK:",scenario)
	quit(0 if failures.is_empty() else 1)
