extends SceneTree
## Offline UI fixture: no project writes, provider calls or server connections.
var _failure := ""
var _operations: Array = []

func _initialize():
	call_deferred("check_layout")

func wait_frames(count = 8):
	for n in range(count): await process_frame

func require(condition, message):
	if not condition and _failure.is_empty():
		_failure = message
		push_error(message)
	return condition

func press_sidebar(screen, caption):
	for button in screen.find_children("*","Button",true,false):
		if button.text == caption and button.toggle_mode:
			button.button_pressed = not button.button_pressed
			button.pressed.emit()
			return
	require(false,"Sidebar control missing: " + caption)

func check_fields(screen):
	for input in screen.inspector.find_children("*","Control",true,false):
		if not input.is_visible_in_tree(): continue
		if not (input is SpinBox or input is LineEdit or input is OptionButton): continue
		require(input.get_global_rect().position.x >= -1
			and input.get_global_rect().end.x <= screen.size.x + 1,
			"Inspector field escapes workspace: %s" % input.get_class())
		if input is SpinBox:
			var edit = input.get_line_edit()
			var text_width = edit.get_theme_font("font").get_string_size(edit.text,
				HORIZONTAL_ALIGNMENT_LEFT,-1,edit.get_theme_font_size("font_size")).x
			var available = edit.size.x - edit.get_theme_stylebox("normal").get_minimum_size().x
			require(text_width <= available,
				"Inspector number is clipped: %s needs %.1f, available %.1f" % [edit.text,text_width,available])

func check_action_dialogs(screen, window, row, directory):
	var emitted = []
	screen.actions.operations_requested.disconnect(screen.edit)
	screen.actions.operations_requested.connect(func(ops): emitted.append(ops))
	for kind in ["mirror","align","repeat"]:
		screen.actions.show_form(kind,[row.id],{row.id:row,"target":{
			"name":"Очень длинное имя детали для выбора цели выравнивания"}})
		await wait_frames()
		var dialog = null
		for child in screen.actions.get_children():
			if child is ConfirmationDialog: dialog = child
		if not require(dialog != null,"Missing action dialog: " + kind): return
		require(dialog.size.x <= window.size.x and dialog.size.y <= window.size.y,
			"Action dialog escapes its window: %s %s > %s" % [kind,dialog.size,window.size])
		if kind == "repeat":
			await RenderingServer.frame_post_draw
			dialog.get_texture().get_image().save_png(directory.path_join("layout-action.png"))
		dialog.get_ok_button().pressed.emit()
		await wait_frames(2)
		require(emitted.size() > 0 and emitted.back().size() == 1,
			"Action must emit exactly one operation: " + kind)
		if emitted.size() > 0:
			var operation = emitted.back()[0]
			require(operation.op == kind and operation.ids == [row.id] and operation.space == "world",
				"Action form changed its command contract: " + kind)
			if kind == "align": require(operation.target == "target","Wrong alignment target")
			if kind == "repeat": require(operation.count == 1 and operation.step == [1.0,0.0,0.0],"Wrong repeat defaults")
		require(emitted.size() == ["mirror","align","repeat"].find(kind)+1,"Duplicate action submission")
	screen.actions.show_form("align",[row.id],{row.id:row})
	await wait_frames()
	for child in screen.actions.get_children():
		if child is ConfirmationDialog:
			require(child.get_ok_button().disabled,"Alignment without a target must be disabled")
			child.get_cancel_button().pressed.emit()
	await wait_frames(2)

func check_layout():
	create_timer(55).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://capture.json"))
	var window = Window.new()
	window.title = "Modeling layout — isolated regression"
	window.size = Vector2i(1440, 900)
	root.add_child(window)
	var screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	screen.theme = EditorInterface.get_editor_theme()
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await wait_frames()
	var row = {"id":"e_0c914c94cd8a0af3e794819f13930474c0", "type":"box",
		"name":"Корпус с очень длинным названием детали", "parent":null, "order":0,
		"position":[-0.125,0.496,0], "basis":[1,0,0,0,1,0,0,0,1], "pivot":[0,0,0],
		"geometry":{"size":[1.2,0.6,0.8]}, "material":"wood", "visible":true, "locked":false}
	var materials = {"wood":{"name":"Материал с очень длинным названием для проверки ширины",
		"color":[0.55,0.33,0.17,1], "metallic":0.0, "roughness":0.7}}
	screen._elements[row.id] = row
	screen._build_tree()
	screen.inspector.display(row, materials)
	# A native mesh is only a local visual fixture, never authoritative geometry.
	var mesh = MeshInstance3D.new()
	mesh.mesh = BoxMesh.new()
	mesh.mesh.size = Vector3(1.2,0.6,0.8)
	mesh.position.y = 0.3
	var material = StandardMaterial3D.new()
	material.albedo_color = Color(0.55,0.33,0.17)
	mesh.material_override = material
	screen.viewport.parts.add_child(mesh)
	screen.viewport.fit({"center":[0,0.3,0],"size":[1.2,0.6,0.8]})
	screen.status.text = "Новая модель · ревизия 3 · 1 деталь · Не сохранено в проект. Изменения можно отменить."
	var sizes = []
	for width in [1440,1120,840,560]:
		window.size = Vector2i(width,900 if width == 1440 else 760)
		await wait_frames(16)
		if not require(screen.size.x <= window.size.x + 1,
			"Workspace escapes its area at width %d: %s" % [width,screen.size]): break
		if not require(screen.viewport.size.x >= 220, "Viewport collapsed at width %d" % width): break
		if not require(screen.viewport.get_global_rect().end.x <= screen.size.x + 1,
			"Viewport escapes workspace"): break
		if screen.inspector.is_visible_in_tree(): check_fields(screen)
		var coordinates = screen.inspector.find_children("*","SpinBox",true,false)
		var number = coordinates[0]
		if width == 1440:
			require(is_equal_approx(coordinates[0].global_position.y,coordinates[1].global_position.y),
				"Wide XYZ layout should remain compact")
		sizes.append({"width":width,"workspace":screen.size.x,"viewport":screen.viewport.size.x,
			"inspector":screen.inspector.size.x,"number_minimum":number.get_combined_minimum_size().x,
			"number_width":number.size.x})
		if width in [1440,840]:
			await RenderingServer.frame_post_draw
			window.get_texture().get_image().save_png(fixture.directory.path_join(
				"layout-wide.png" if width == 1440 else "layout-narrow.png"))
	if not _failure.is_empty():
		quit(41); return
	# Very narrow mode deliberately shows one surface; switching is reversible.
	require(screen.viewport.is_visible_in_tree(),"Narrow layout should start with the viewport")
	press_sidebar(screen,"Свойства")
	await wait_frames()
	require(screen.inspector.is_visible_in_tree() and not screen.viewport.is_visible_in_tree(),
		"Narrow properties toggle did not replace the viewport")
	check_fields(screen)
	press_sidebar(screen,"Детали")
	await wait_frames()
	require(screen.tree.is_visible_in_tree() and not screen.inspector.is_visible_in_tree(),
		"Narrow parts toggle did not replace properties")
	press_sidebar(screen,"Детали")
	await wait_frames()
	require(screen.viewport.is_visible_in_tree(),"Closing a narrow sidebar did not restore the viewport")
	# All sections, including long material names, must fit when opened.
	window.size = Vector2i(840,760)
	await wait_frames()
	if not screen.inspector.is_visible_in_tree(): press_sidebar(screen,"Свойства")
	for button in screen.inspector.find_children("*","Button",true,false):
		if button.toggle_mode: button.button_pressed = true
	await wait_frames()
	check_fields(screen)
	screen.inspector.display(row,materials)
	await wait_frames()
	require(screen.inspector._expanded.get("Материал",false),"Section state was lost on refresh")
	check_fields(screen)
	# Exercise native gizmo buttons rather than trusting their visual labels.
	for button in screen.find_children("*","Button",true,false):
		if button.tooltip_text == "Поворот": button.pressed.emit()
	require(screen.viewport.gizmo.mode == "rotate","Rotation toolbar button is disconnected")
	window.size = Vector2i(560,760)
	await wait_frames()
	await check_action_dialogs(screen,window,row,fixture.directory)
	screen._layout._show_connection()
	await wait_frames()
	require(screen._layout._connection.size.x <= window.size.x
		and screen._layout._connection.size.y <= window.size.y,"Connection dialog escapes its window")
	await RenderingServer.frame_post_draw
	screen._layout._connection.get_texture().get_image().save_png(fixture.directory.path_join("layout-connection.png"))
	screen._layout._connection.hide()
	# One explicit apply emits exactly one unchanged operation shape.
	screen.inspector.operations_requested.disconnect(screen.edit)
	screen.inspector.operations_requested.connect(func(ops): _operations.append(ops))
	var inputs = screen.inspector.find_children("*","SpinBox",true,false)
	inputs[0].value = 0.125
	for button in screen.inspector.find_children("*","Button",true,false):
		if button.text == "Применить":
			button.pressed.emit(); break
	require(_operations.size() == 1, "Apply must emit once")
	if _operations.size() == 1:
		var operation = _operations[0]
		require(operation.size() == 1 and operation[0].size() == 3
			and operation[0].op == "set" and operation[0].id == row.id
			and operation[0].changes.keys() == ["position"], "UI changed the geometry contract: %s" % [operation])
		var position = operation[0].changes.position
		require(position.size() == 3 and is_equal_approx(position[0],0.125)
			and is_equal_approx(position[1],0.496) and is_zero_approx(position[2]),
			"Position inputs emitted different coordinates: %s" % [position])
	row.locked = true
	screen.inspector.display(row,materials)
	await wait_frames()
	require(screen.inspector.find_children("*","SpinBox",true,false).is_empty(),
		"Locked inspector exposes transform controls")
	screen.inspector.display({}, {})
	await wait_frames()
	require(screen.inspector.find_children("*","LineEdit",true,false).is_empty(),
		"Empty inspector retains stale editors")
	var evidence = FileAccess.open(fixture.evidence,FileAccess.WRITE)
	evidence.store_string(JSON.stringify({"sizes":sizes,"single_apply":true,"locked":true,"empty":true,
		"sidebar_switches":true,"expanded_sections":true,"gizmo_toolbar":true,"action_dialogs":true,
		"connection_dialog":true,"no_align_target":true}))
	evidence.close()
	window.queue_free()
	await wait_frames(2)
	if not _failure.is_empty(): quit(42); return
	print("MODELING_LAYOUT_OK")
	quit(0)
