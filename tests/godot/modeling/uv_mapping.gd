@tool
extends EditorPlugin
## Actual inspector widgets -> owned packaged HTTP -> saved source/native scene.
var screen: Control
var window: Window
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func _enter_tree() -> void:
	root.show()
	call_deferred("run")

func idle() -> void:
	await process_frame
	while screen._working or screen.client.busy: await process_frame
	await process_frame

func widget(name: String):
	var node = screen.inspector.find_child(name,true,false)
	assert(node != null,"Missing real UV control: " + name)
	return node

func button(text: String):
	for node in screen.find_children("*","Button",true,false):
		if node.text == text or node.tooltip_text == text: return node
	assert(false,"Missing real native button: " + text)
	return null

func press(control) -> void:
	var revision = screen.client.revision
	control.pressed.emit()
	await idle()
	assert(screen.client.revision == revision+1,screen.status.text)

func choose_face(face: String) -> void:
	var choice = widget("UVFace")
	var selected := -1
	for i in choice.item_count:
		if choice.get_item_text(i) == face: selected = i
	assert(selected >= 0,"Missing semantic face: " + face)
	var revision = screen.client.revision
	choice.select(selected)
	choice.item_selected.emit(selected)
	await process_frame
	assert(screen.client.revision == revision,"Selection must not migrate or save")

func uv(id: String):
	var answer: Dictionary = await screen.client.command("meshes",{"ids":[id]})
	assert(answer.ok,str(answer))
	return answer.result.meshes[0].uvs

func assert_rendered_uv(id: String) -> void:
	var expected = await uv(id)
	var rendered = screen.viewport._nodes[id].mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV]
	assert(rendered.size() == expected.size())
	for i in rendered.size():
		assert(rendered[i].is_equal_approx(Vector2(expected[i][0],expected[i][1])))

func dialog(title: String):
	for node in screen.get_children():
		if node is ConfirmationDialog and node.title == title and not node.is_queued_for_deletion(): return node
	assert(false,"Missing native dialog: " + title)
	return null

func run() -> void:
	get_tree().create_timer(65).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	window = Window.new()
	window.size = Vector2i(1440,1000)
	window.transient = true
	window.exclusive = true
	root.add_child(window)
	screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	screen.theme = EditorInterface.get_editor_theme()
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	screen.port_selector.value = fixture.port
	screen.publication.automatic_toggle.button_pressed = false
	# Open through the real native path dialog, not inspector.display/populated data.
	screen.publication.choose_open()
	var opening = dialog("Открыть редактируемый исходник")
	opening.find_children("*","LineEdit",true,false)[0].text = "res://legacy.gamodel.json"
	opening.get_ok_button().pressed.emit()
	await idle()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	await screen._viewport_selection("part")
	button("Материал").button_pressed = true
	var original = await uv("part")
	var private_uv = await uv("private")
	var revision = screen.client.revision
	await screen.refresh()
	assert(screen.client.revision == revision and await uv("part") == original)
	assert(not screen._materials.default.texture.has("uv_mode"))
	assert(screen.inspector.find_child("UVApply",true,false) == null)
	await press(widget("UVMigrate"))
	assert(screen._materials.default.texture.uv_mode == "meter_tile")
	assert(screen._materials.default.texture.repeat)
	assert(screen._materials.other.texture == {"path":"res://tile.png","source":null,"filter":"nearest",
		"repeat":false,"uv_mode":"legacy","uv_faces":{}})
	assert(await uv("private") == private_uv)
	await press(button("Отменить"))
	assert(not screen._materials.default.texture.has("uv_mode"))
	assert(await uv("part") == original)
	await press(button("Повторить отменённое"))
	# Independent controls commit once; selecting/editing widgets alone does not save.
	await choose_face("front/-Z")
	widget("UVRotation").select(1)
	widget("UVFlipU").button_pressed = true
	widget("UVTileU").value = .25
	widget("UVTileV").value = 2
	revision = screen.client.revision
	await process_frame
	assert(screen.client.revision == revision)
	await press(widget("UVApply"))
	var mapped = await uv("part")
	for i in range(16,20):
		# Box front defaults U∈{0,2}, V∈{0,1}: rotation then U mirror, density.
		assert(mapped[i][0] in [0.0,4.0] and mapped[i][1] in [0.0,1.0])
	await assert_rendered_uv("part")
	await press(button("Отменить"))
	assert(screen._materials.default.texture.uv_faces.is_empty())
	await press(button("Повторить отменённое"))
	assert(await uv("part") == mapped)
	await press(widget("UVReset"))
	assert(screen._materials.default.texture.uv_faces.is_empty())
	await press(button("Отменить"))
	assert(await uv("part") == mapped)
	# A per-part material is a true binding/UV copy, and one Undo removes the copy.
	var copied = screen._materials.default.texture.duplicate(true)
	await press(button("Новый для этой детали"))
	var material: String = screen._elements.part.material
	assert(material != "default" and screen._materials[material].texture == copied)
	await press(button("Отменить"))
	assert(screen._elements.part.material == "default" and not screen._materials.has(material))
	await screen._viewport_selection("cylinder")
	await choose_face("side/2")
	widget("UVRotation").select(2)
	widget("UVFlipV").button_pressed = true
	widget("UVTileV").value = .5
	await press(widget("UVApply"))
	assert(await uv("part") == mapped) # A box has no side/2 address.
	await choose_face("top/+Y")
	widget("UVRotation").select(3)
	await press(widget("UVApply"))
	assert(screen._materials.default.texture.uv_faces.size() == 3)
	await assert_rendered_uv("cylinder")
	var shared_box = await uv("part")
	assert(shared_box.slice(16,20) == mapped.slice(16,20))
	assert(shared_box.slice(12,16) != mapped.slice(12,16)) # Shared top also changes the box.
	assert(await uv("private") == private_uv)
	# Explicit native preview and confirmation; serializer receives baked UV only.
	await screen.publication.prepare("res://saved.gamodel.json")
	var preview = dialog("Полный preview файловой транзакции")
	assert(not FileAccess.file_exists("res://saved.gamodel.json"))
	preview.get_ok_button().pressed.emit()
	await idle()
	assert(FileAccess.file_exists("res://saved.tscn"),screen.status.text)
	var saved = JSON.parse_string(FileAccess.get_file_as_string("res://saved.gamodel.json"))
	assert(saved.schema_version == 4)
	var packed = ResourceLoader.load("res://saved.tscn","PackedScene",ResourceLoader.CACHE_MODE_IGNORE)
	assert(packed is PackedScene)
	var instance = packed.instantiate()
	for node in instance.get_children():
		var id = node.get_meta("gamodel_id","")
		if id not in ["part","cylinder","private"]: continue
		var expected = await uv(id)
		var arrays = node.get_child(0).mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV]
		assert(arrays.size() == expected.size())
		for i in arrays.size(): assert(arrays[i].is_equal_approx(Vector2(expected[i][0],expected[i][1])))
	instance.free()
	# Reopen the saved v4 source through native UI and retain the controls/settings.
	var identity = screen.client.identity.duplicate(true)
	await screen._finish_close(false)
	screen.publication.choose_open()
	opening = dialog("Открыть редактируемый исходник")
	opening.find_children("*","LineEdit",true,false)[0].text = "res://saved.gamodel.json"
	opening.get_ok_button().pressed.emit()
	await idle()
	assert(screen.client.identity.session_id != identity.session_id)
	await screen._viewport_selection("part")
	await choose_face("front/-Z")
	assert(widget("UVRotation").selected == 1 and widget("UVFlipU").button_pressed)
	assert(widget("UVTileU").value == .25 and widget("UVTileV").value == 2)
	screen.viewport.fit(screen._state.summary.bounds)
	await process_frame
	await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(fixture.screenshot) == OK)
	assert(screen.viewport.view.get_texture().get_image().save_png(fixture.viewport_screenshot) == OK)
	window.exclusive = false
	root.show()
	window.hide()
	root.grab_focus()
	for frame in 8: await process_frame
	window.queue_free()
	for frame in 8: await process_frame
	print("MODELING_NATIVE_UV_MAPPING_OK")
	get_tree().quit(0)
