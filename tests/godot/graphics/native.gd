@tool
extends EditorPlugin
var failure := ""
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("run")

func wait_frames(count = 8):
	for index in count: await process_frame

func require(value, message):
	if not value and failure.is_empty(): failure = message; push_error(message)
	return value

func mouse(window, pressed, position, motion = false):
	var event = InputEventMouseMotion.new() if motion else InputEventMouseButton.new()
	event.position = position; event.global_position = position
	if motion: event.button_mask = MOUSE_BUTTON_MASK_LEFT
	else: event.button_index = MOUSE_BUTTON_LEFT; event.pressed = pressed
	window.push_input(event,true)

func stroke(window, first, last):
	mouse(window,true,first); mouse(window,true,last,true); mouse(window,false,last)

func run():
	create_timer(65).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://capture.json"))
	var window = Window.new(); window.title = "Graphics · isolated native acceptance"; window.size = Vector2i(1440,900); window.transient = true; window.exclusive = true; root.add_child(window)
	var screen = load("res://addons/godot_agent/editor/native/graphics/workspace.gd").new()
	screen.theme = EditorInterface.get_editor_theme(); window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await wait_frames()
	var doc = fixture.document
	# Native display fixture only. Actual committed pixels are checked by the server roundtrip.
	var image = Image.create(32,32,false,Image.FORMAT_RGBA8); image.fill(Color.TRANSPARENT)
	for y in range(6,26):
		for x in range(8,24): image.set_pixel(x,y,Color8(238,143,71,255) if y < 18 else Color8(62,100,150,255))
	doc.layers[0].pixels = Marshalls.raw_to_base64(image.get_data())
	screen._document = doc; screen._layer = "layer_1"
	screen.canvas.display(doc,doc.layers[0].pixels); screen.canvas.layer_id = "layer_1"
	screen.layers.add_item("Слой пиксельного героя"); screen.layers.set_item_metadata(0,"layer_1"); screen.layers.select(0)
	screen.select_layer(0); screen.mini_preview.texture = screen.canvas._texture
	var sizes = []
	for width in [1440,840,560]:
		print("GRAPHICS_STAGE layout ",width)
		window.size = Vector2i(width,900 if width == 1440 else 760); await wait_frames()
		screen.canvas.fit(); await wait_frames(2)
		require(screen.size.x <= width+1,"Graphics workspace escapes width")
		require(screen.canvas.size.x >= 150 and screen.canvas.size.y >= 160,"Canvas is unusable")
		for input in screen.find_children("*","Control",true,false):
			if input.is_visible_in_tree() and (input is SpinBox or input is ColorPickerButton or input is OptionButton or input is LineEdit):
				require(input.get_global_rect().end.x <= width+1,"Graphics input clipped: "+input.get_class())
		sizes.append({"width":width,"canvas_width":screen.canvas.size.x})
		# The editor can suppress idle draws when the owned window loses focus.
		RenderingServer.force_draw(false)
		if width == 1440: window.get_texture().get_image().save_png(fixture.directory.path_join("graphics-wide.png"))
		if width == 560: window.get_texture().get_image().save_png(fixture.directory.path_join("graphics-narrow.png"))
	# Exercise routed GUI events, not direct operation construction.
	print("GRAPHICS_STAGE input")
	var emitted = []
	for connection in screen.canvas.operation_requested.get_connections(): screen.canvas.operation_requested.disconnect(connection.callable)
	screen.canvas.operation_requested.connect(func(operation): emitted.append(operation))
	var start = screen.canvas.global_position+screen.canvas.origin()+Vector2(2.5,3.5)*screen.canvas.zoom
	var end = screen.canvas.global_position+screen.canvas.origin()+Vector2(7.5,5.5)*screen.canvas.zoom
	stroke(window,start,end); await wait_frames(2)
	require(emitted.size() == 1,"One physical stroke must emit one operation: "+str(emitted))
	if not emitted.is_empty():
		require(emitted[0].op == "paint" and emitted[0].points == [[2,3],[7,5]] and emitted[0].layer == "layer_1","Native pixel coordinates changed: "+str(emitted))
	var pencil_ok = emitted.size() == 1
	emitted.clear()
	var shortcut = InputEventKey.new(); shortcut.pressed = true; shortcut.keycode = KEY_L
	window.push_input(shortcut,true)
	require(screen.canvas.tool == "line","Focused L shortcut did not select line")
	stroke(window,start,end)
	require(emitted.size() == 1 and emitted[0].points == [[2,3],[7,5]],"Line must emit two endpoints as one stroke: "+str(emitted))
	mouse(window,true,start)
	var changed = doc.duplicate(true); changed.revision = int(doc.revision)+1
	screen.canvas.display(changed,changed.layers[0].pixels)
	mouse(window,false,end)
	require(emitted.size() == 1,"Stale gesture committed after document revision changed")
	mouse(window,true,start); screen.canvas.hide(); screen.canvas.show(); mouse(window,false,end)
	require(emitted.size() == 1,"Hidden canvas retained an unfinished gesture")
	screen.generator.descriptors = fixture.generators
	print("GRAPHICS_STAGE gpu")
	var gpu = await screen.generator.bake(16,16,{"version":1,"preset":"checker","params":{"color_a":[255,0,0,255],"color_b":[0,0,255,255],"scale":4,"seed":0}})
	require(gpu.ok,"GPU generator failed")
	if gpu.ok:
		require(gpu.image.get_pixel(0,0).r > .98 and gpu.image.get_pixel(4,0).b > .98 and gpu.image.get_pixel(0,4).b > .98,"GPU checker pixels wrong")
		require(gpu.image.get_data().size() == 16*16*4,"GPU bake not RGBA8")
	var bytes_view = preload("res://addons/godot_agent/editor/native/modeling/publication_bytes.gd")
	require(bytes_view.text(PackedByteArray([255,192,128])).ends_with("ffc080"),"Invalid UTF-8 must have a lossless HEX preview")
	require(bytes_view.text("Пример".to_utf8_buffer()) == "Пример","UTF-8 preview changed text")
	require(bytes_view.png_texture(image.save_png_to_buffer()) != null,"Valid bounded PNG preview is missing")
	var output = FileAccess.open(fixture.directory.path_join("graphics.json"),FileAccess.WRITE)
	output.store_string(JSON.stringify({"gesture":pencil_ok,"gpu":gpu.ok,"sizes":sizes,"line":emitted.size() == 1,"stale_gesture_refused":emitted.size() == 1})); output.close()
	# Return ownership to the editor before destroying its last exclusive window.
	window.exclusive = false; root.show(); window.hide(); root.grab_focus(); await wait_frames()
	window.queue_free(); await wait_frames()
	if failure.is_empty():
		print("GRAPHICS_NATIVE_OK")
		quit(0)
	else: quit(41)
