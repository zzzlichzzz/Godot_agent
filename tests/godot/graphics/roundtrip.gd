@tool
extends EditorPlugin
const TARGET = "res://art/native/native.gagraphics.json"
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("run")

func frames(count = 3):
	for index in count: await process_frame

func idle(screen):
	await process_frame
	while screen._working or screen.client.busy: await process_frame
	await frames()

func dialog(parent, title):
	for child in parent.get_children():
		if child is ConfirmationDialog and child.visible and child.title == title: return child
	return null

func run():
	create_timer(65).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window = Window.new(); window.size = Vector2i(1440,900); window.transient = true; window.exclusive = true; root.add_child(window)
	var host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme(); window.add_child(host)
	host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); host.current_tab = 1
	await frames(6)
	var screen = host.graphics
	screen.client.local_port = int(fixture.port); host.modeling.port_selector.value = int(fixture.port)
	# Exercise the production native New form, not a hand-built alternate pixel executor.
	screen.actions.new_dialog()
	var create = dialog(screen,"Новый пиксельный рисунок"); assert(create != null)
	create.get_ok_button().pressed.emit(); await idle(screen)
	assert(not screen.client.identity.is_empty(),screen.status.text)
	assert(screen._document.width == 32 and screen._document.layers.size() == 1)
	screen.canvas.fit(); screen.canvas.ink = Color.RED; await frames()
	var start = screen.canvas.global_position+screen.canvas.origin()+Vector2(2.5,3.5)*screen.canvas.zoom
	var end = screen.canvas.global_position+screen.canvas.origin()+Vector2(7.5,5.5)*screen.canvas.zoom
	var down = InputEventMouseButton.new(); down.button_index = MOUSE_BUTTON_LEFT; down.pressed = true; down.position = start; down.global_position = start
	window.push_input(down,true)
	var motion = InputEventMouseMotion.new(); motion.position = end; motion.global_position = end; motion.button_mask = MOUSE_BUTTON_MASK_LEFT
	window.push_input(motion,true)
	var up = InputEventMouseButton.new(); up.button_index = MOUSE_BUTTON_LEFT; up.position = end; up.global_position = end; window.push_input(up,true)
	await idle(screen)
	assert(screen.client.revision == 1,screen.status.text)
	assert(screen.canvas._texture.get_image().get_pixel(2,3) == Color.RED)
	await screen.history("undo"); assert(screen.canvas._texture.get_image().get_pixel(2,3).a == 0)
	await screen.history("redo"); assert(screen.canvas._texture.get_image().get_pixel(2,3) == Color.RED)
	print("GRAPHICS_HTTP_STAGE pixels")
	var available = await screen.client.command("generators"); assert(available.ok,str(available))
	screen.generator.descriptors = available.result.items
	var recipe = {"version":1,"preset":"checker","params":{"color_a":[255,0,0,255],"color_b":[0,0,255,255],"scale":4,"seed":0}}
	var baked = await screen.generator.bake(32,32,recipe); assert(baked.ok)
	await screen.edit([{"op":"shader_add","id":"shader_native","name":"GPU checker","generator":recipe,"pixels":baked.pixels}])
	assert(screen._document.layers.size() == 2,screen.status.text)
	var expected_recipe = JSON.parse_string(JSON.stringify(recipe))
	assert(screen._document.layers[1].generator == expected_recipe,str(screen._document.layers[1].generator))
	# Reopening generator settings is non-destructive; cancellation changes no revision.
	screen.select_layer(0)
	await screen.actions.generator_dialog(true)
	var generator_dialog = dialog(screen,"Настроить шейдерный слой"); assert(generator_dialog != null)
	assert(generator_dialog.get_ok_button().disabled)
	var generator_colors = generator_dialog.find_children("*","ColorPickerButton",true,false)
	assert(generator_colors.size() == 2 and generator_colors[0].color == Color.RED and generator_colors[1].color == Color.BLUE)
	generator_dialog.get_cancel_button().pressed.emit(); await frames()
	assert(screen.client.revision == 4)
	var original = screen.client.identity.duplicate(true)
	assert(screen.publication.automatic_enabled and host.modeling.publication.automatic_enabled)
	# Revocation while prepare is in flight must prevent the scheduled file effect.
	screen.publication.set_automatic.call_deferred(false)
	await screen.publication.prepare(TARGET)
	assert(not FileAccess.file_exists(TARGET) and dialog(screen,"Полный preview файловой транзакции") == null)
	screen.publication.set_automatic(true)
	var old_port = screen.client.local_port
	screen.client.set_deferred("local_port",old_port+1)
	await screen.publication.prepare(TARGET)
	screen.client.local_port = old_port
	assert(not FileAccess.file_exists(TARGET),"Changed port must invalidate pending automatic consent")
	screen.publication.automatic_toggle.button_pressed = false
	assert(not host.modeling.publication.automatic_enabled,"Permission switch must synchronize across modes")
	await screen.publication.prepare(TARGET)
	var preview = dialog(screen,"Полный preview файловой транзакции"); assert(preview != null,screen.status.text)
	assert(preview.find_children("*","TextEdit",true,false).size() == 8)
	var preview_image = preview.find_child("PublishedImageAfter",true,false)
	assert(preview_image is TextureRect and preview_image.texture != null,"PNG after-image must be visible before consent")
	assert(preview_image.texture.get_image().get_pixel(0,0).r > .98)
	assert(not DirAccess.dir_exists_absolute("res://art"))
	preview.get_cancel_button().pressed.emit(); await idle(screen)
	assert(not DirAccess.dir_exists_absolute("res://art"))
	screen.publication.automatic_toggle.button_pressed = true
	assert(host.modeling.publication.automatic_enabled)
	await screen.publication.prepare(TARGET); await idle(screen)
	assert(dialog(screen,"Полный preview файловой транзакции") == null,"Default-on consent must not ask again")
	assert(FileAccess.file_exists(TARGET) and not screen._state.dirty,screen.status.text)
	var png = Image.new(); assert(png.load("res://art/native/native.png") == OK)
	assert(png.get_pixel(0,0).r > .98 and png.get_pixel(4,0).b > .98)
	var filesystem = EditorInterface.get_resource_filesystem(); filesystem.scan(); await frames()
	while filesystem.is_scanning(): await process_frame
	await frames(10)
	var packed = ResourceLoader.load("res://art/native/native.tscn","PackedScene",ResourceLoader.CACHE_MODE_IGNORE)
	assert(packed is PackedScene)
	var sprite = packed.instantiate(); assert(sprite is Sprite2D and sprite.texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST)
	assert(sprite.texture.get_image().get_pixel(0,0).r > .98); sprite.free()
	var material = ResourceLoader.load("res://art/native/native.tres","StandardMaterial3D",ResourceLoader.CACHE_MODE_IGNORE)
	assert(material is StandardMaterial3D and material.albedo_texture.get_image().get_pixel(4,0).b > .98)
	print("GRAPHICS_HTTP_STAGE resources")
	# Same public cross-mode dialog as the user: separate material is the safe default.
	host.current_tab = 0; await host.modeling._new()
	await host.modeling.edit([{"op":"add","id":"body","type":"box"},
		{"op":"add","id":"barrel","type":"cylinder","geometry":{"radius":0.4,"height":1.2,"segments":8}},
		{"op":"set","id":"barrel","changes":{"position":[1.4,0,0]}}])
	for id in ["body","barrel"]:
		print("GRAPHICS_HTTP_STAGE texture "+id)
		host.modeling._selection = [id]; await host.modeling._show_selection()
		host.current_tab = 1; screen.texture_requested.emit(); await frames()
		var assignment = dialog(host,"Назначить текстуру модели"); assert(assignment != null,screen.status.text)
		assignment.get_ok_button().pressed.emit(); await idle(host.modeling)
		var element = host.modeling._elements[id]
		var rows = await host.modeling.client.command("read",{"query":{"view":"materials"}}); assert(rows.ok,str(rows))
		var linked = false
		for row in rows.result.items:
			if row.id == element.material: linked = row.texture.path == "res://art/native/native.png" and row.texture.source == TARGET
		assert(linked,str(rows))
		var part = host.modeling.viewport._nodes[id]
		assert(part.mesh.surface_get_arrays(0)[Mesh.ARRAY_TEX_UV].size() == (24 if id == "body" else 50))
		assert(part.material_override.albedo_texture is ImageTexture,"Actual model preview must load PNG")
		assert(part.material_override.albedo_texture.get_image().get_pixel(4,0).b > .98)
		assert(part.material_override.texture_filter == BaseMaterial3D.TEXTURE_FILTER_NEAREST)
	print("GRAPHICS_HTTP_STAGE model")
	host.current_tab = 1; await frames(); RenderingServer.force_draw(false)
	assert(window.get_texture().get_image().save_png(fixture.screenshot) == OK)
	# Close/reopen proves recipes/layers remain editable, not just a flattened PNG.
	var closed = await screen.client.command("close",{"discard":false}); assert(closed.ok,str(closed))
	await screen.load_path(TARGET)
	print("GRAPHICS_HTTP_STAGE reopened")
	assert(screen.client.identity.document_id == original.document_id and screen.client.identity.session_id != original.session_id)
	assert(screen._document.layers[1].generator == expected_recipe and screen._document.layers[1].pixels == baked.pixels)
	var plans = await screen.client.command("publish_list"); assert(plans.ok,str(plans))
	var committed = {}
	for item in plans.result.items:
		if item.state == "COMMITTED": committed = item
	assert(not committed.is_empty())
	# Godot owns this import sidecar; publication rollback must not delete it.
	var imported_before = FileAccess.get_file_as_bytes("res://art/native/native.png.import")
	assert(not imported_before.is_empty())
	screen.publication._confirm_rollback(committed)
	var rollback = dialog(screen,"Откат записанных файлов"); assert(rollback != null)
	rollback.get_ok_button().pressed.emit(); await idle(screen)
	print("GRAPHICS_HTTP_STAGE rollback")
	for path in [TARGET,"res://art/native/native.png","res://art/native/native.tscn","res://art/native/native.tres"]:
		assert(not FileAccess.file_exists(path),screen.status.text)
	assert(FileAccess.get_file_as_bytes("res://art/native/native.png.import") == imported_before,
		"Rollback must preserve engine-owned import bytes")
	window.exclusive = false; root.show(); window.hide(); root.grab_focus(); await frames(8)
	window.queue_free(); await frames(8)
	print("GRAPHICS_INSTALLED_ROUNDTRIP_OK")
	quit(0)
