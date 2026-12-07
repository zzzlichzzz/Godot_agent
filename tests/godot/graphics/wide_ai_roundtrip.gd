@tool
extends EditorPlugin
## Independent wide acceptance: automated input on real controls, never a human-click claim.
var root: Window:
	get: return get_tree().root

func _enter_tree(): call_deferred("run")

func frames(count = 3):
	for i in count: await get_tree().process_frame

func idle(screen):
	var quiet_frames = 0
	while quiet_frames < 6:
		await frames(1)
		if screen._working or screen.client.busy or screen.mcp._client.busy:
			quiet_frames = 0
		else:
			quiet_frames += 1

func write(path, value):
	var file = FileAccess.open(path,FileAccess.WRITE)
	assert(file != null, "Cannot write owned fixture rendezvous: "+path)
	file.store_string(JSON.stringify(value)); file.close()

func wait_file(path):
	while not FileAccess.file_exists(path): await frames(1)
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(path))
	assert(parsed is Dictionary, "Invalid fixture rendezvous: "+path)
	return parsed

func mouse(window, pressed, position):
	var event = InputEventMouseButton.new()
	event.position = position; event.global_position = position
	event.button_index = MOUSE_BUTTON_LEFT; event.pressed = pressed
	window.push_input(event,true)

func activate(control):
	assert(control.is_visible_in_tree() and not control.disabled, "Native target is not available")
	# Mouse-button push_input does not establish BaseButton's OS-derived hover.
	# Focus + Space exercises the real native button through keyboard input instead.
	var activation = {"presses":0}
	control.pressed.connect(func(): activation.presses += 1, CONNECT_ONE_SHOT)
	control.grab_focus()
	var viewport = control.get_window()
	assert(viewport.gui_get_focus_owner() == control, "Native button did not receive focus")
	for down in [true,false]:
		var event = InputEventKey.new(); event.keycode = KEY_SPACE; event.pressed = down
		viewport.push_input(event,true)
	assert(activation.presses == 1, "Native keyboard activation must press exactly once")
	await frames()

func visible_dialog(parent, title):
	var found: ConfirmationDialog
	for child in parent.find_children("*","ConfirmationDialog",true,false):
		if child.visible and child.title == title:
			assert(found == null, "Ambiguous native dialog: "+title)
			found = child
	assert(found != null, "Expected real visible native dialog: "+title)
	return found

func paint_pixel(screen, x, y, color):
	screen.color.color = color; screen.color.color_changed.emit(color)
	screen.canvas.grab_focus()
	var position = screen.canvas.global_position+screen.canvas.origin()+Vector2(x+0.5,y+0.5)*screen.canvas.zoom
	assert(screen.canvas.get_global_rect().has_point(position), "Source pixel is outside native canvas")
	mouse(screen.get_window(),true,position); mouse(screen.get_window(),false,position)
	await idle(screen)

func history_key(screen, redo):
	screen.canvas.grab_focus()
	var event = InputEventKey.new()
	event.keycode = KEY_Z; event.ctrl_pressed = true; event.shift_pressed = redo; event.pressed = true
	screen.get_window().push_input(event,true)
	event = event.duplicate(); event.pressed = false
	screen.get_window().push_input(event,true)
	await idle(screen)

func verify_document(screen, source, revision, applied):
	var count = 6 if applied else 1
	assert(screen.client.revision == revision,screen.status.text)
	assert(int(screen._document.revision) == revision)
	assert(int(screen._document.width) == 128 and int(screen._document.height) == 64)
	assert(screen._document.layers.size() == count and screen.layers.item_count == count)
	assert(screen._document.layers[0] == source.layers[0], "Manual source layer bytes or metadata changed")
	var image = screen.canvas._texture.get_image()
	assert(image.get_width() == 128 and image.get_height() == 64)
	for y in 64:
		for x in 128:
			var expected = Color(0,0,0,0)
			if x == 0 and y == 0: expected = Color8(255,0,0,255)
			elif x == 127 and y == 63: expected = Color8(60,180,80,255)
			elif applied and x >= 62 and x <= 65 and y >= 30 and y <= 31: expected = Color8(20,60,200,255)
			assert(image.get_pixel(x,y) == expected, "Native composite differs at %d,%d" % [x,y])
	return {"revision":revision,"layers":count,"width":128,"height":64,"manual_preserved":true}

func run():
	print("GRAPHICS_WIDE_NATIVE_STAGE start")
	get_tree().create_timer(100).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window = Window.new(); window.title = "Wide staged drawing · automated native acceptance"
	window.size = Vector2i(1100,820); window.transient = true; root.add_child(window)
	var host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme(); window.add_child(host)
	host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); host.current_tab = 1
	await frames(6)
	var screen = host.graphics; screen.client.local_port = int(fixture.port)
	# Use the real new-picture dialog, not an API-created/display-only document.
	screen.actions.new_dialog(); await frames()
	var new_picture = visible_dialog(screen,"Новый пиксельный рисунок")
	var sizes = new_picture.find_children("*","SpinBox",true,false)
	assert(sizes.size() == 2)
	sizes[0].value = 128; sizes[1].value = 64
	await activate(new_picture.get_ok_button()); await idle(screen)
	assert(screen.client.revision == 0 and int(screen._document.width) == 128 and int(screen._document.height) == 64)
	screen.canvas.fit(); await frames()
	await paint_pixel(screen,0,0,Color8(255,0,0,255))
	assert(screen.client.revision == 1)
	await paint_pixel(screen,127,63,Color8(60,180,80,255))
	assert(screen.client.revision == 2 and screen.layers.item_count == 1)
	var source = screen._document.duplicate(true)
	verify_document(screen,source,2,false)
	print("GRAPHICS_WIDE_NATIVE_STAGE created")
	var connected = await wait_file("res://mcp_client.json")
	await screen.mcp.open(); await frames()
	var selector = visible_dialog(screen.mcp,"MCP · рисование по этапам")
	var choices = selector.find_children("*","OptionButton",true,false)
	assert(choices.size() == 1)
	var selected = -1
	for index in choices[0].item_count:
		if choices[0].get_item_text(index).ends_with(str(connected.connection_id)): selected = index
	assert(selected >= 0, "Owned packaged MCP connection not present in native selector")
	choices[0].select(selected)
	await activate(selector.get_ok_button()); await idle(screen)
	var consent = visible_dialog(screen.mcp,"Разрешить пиксельный контекст этому MCP-клиенту?")
	assert(consent.get_ok_button().text == "Разрешить 300 секунд")
	var texts = consent.find_children("*","TextEdit",true,false)
	assert(texts.size() == 1 and texts[0].text.contains("300 секунд / 32 команды"))
	var displayed = JSON.parse_string(texts[0].text.split("\n\n")[0])
	assert(displayed.context.identity == screen.client.identity and int(displayed.context.revision) == 2)
	assert(int(displayed.context.width) == 128 and int(displayed.context.height) == 64)
	assert(displayed.connection_id == connected.connection_id)
	assert(screen.publication.automatic_enabled and screen.publication.automatic_toggle.button_pressed)
	assert(screen.publication.automatic_toggle.is_visible_in_tree(), "Native file checkbox must be visible, not pixel consent")
	write("res://native-prepared.json",{"connection_id":connected.connection_id,"width":128,"height":64})
	await wait_file("res://mcp_prepared_checked.json")
	await activate(consent.get_ok_button()); await idle(screen)
	write("res://native-approved.json",{"identity":screen.client.identity})
	print("GRAPHICS_WIDE_NATIVE_STAGE approved")
	await wait_file("res://mcp_done.json")
	# Exactly as the existing fixture: wait for the asynchronous poller BEFORE refresh.
	await idle(screen)
	await screen.refresh()
	write("res://native-applied.json",verify_document(screen,source,3,true))
	await wait_file("res://mcp_applied_checked.json")
	await history_key(screen,false)
	write("res://native-undone.json",verify_document(screen,source,4,false))
	await wait_file("res://mcp_undo_checked.json")
	await history_key(screen,true)
	write("res://native-redone.json",verify_document(screen,source,5,true))
	await wait_file("res://mcp_redo_checked.json")
	await frames(4)
	RenderingServer.force_draw(false)
	assert(window.get_viewport().get_texture().get_image().save_png(fixture.screenshot) == OK)
	write("res://native-verified.json",{
		"fixture":"wide_ai_roundtrip","width":128,"height":64,"source_revision":2,
		"apply_revision":3,"undo_revision":4,"redo_revision":5,
		"applied_layers":6,"undo_layers":1,"redo_layers":6,
		"one_undo":true,"manual_preserved":true,"native_consent":true,
		"input_route":"Window.push_input (automated fixture)","screenshot":str(fixture.screenshot).get_file()})
	await screen.mcp.revoke(); window.queue_free(); await frames()
	print("GRAPHICS_WIDE_AI_NATIVE_STDIO_OK"); get_tree().quit(0)
