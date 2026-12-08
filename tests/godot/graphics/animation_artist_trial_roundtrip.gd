@tool
extends EditorPlugin
## Runs one preserved artist submission through native consent, apply and playback.

const SELECT := "MCP · пиксельная анимация"
const CONSENT := "Разрешить кадры этой анимации этому MCP-клиенту?"
const REVOKE := "Отозвать MCP"

func _enter_tree() -> void:
	call_deferred("run")

func visible_dialog(holder: Node, title: String) -> ConfirmationDialog:
	for child in holder.get_children():
		if child is ConfirmationDialog and child.visible and child.title == title:
			return child
	return null

func click_button(holder: Node, label: String) -> void:
	for button in holder.find_children("*", "Button", true, false):
		if button.text == label:
			button.pressed.emit()
			return
	assert(false, "Missing native control: " + label)

func marker(name: String, value := {}) -> void:
	var output := FileAccess.open("res://" + name + ".json", FileAccess.WRITE)
	assert(output != null)
	output.store_string(JSON.stringify(value))
	output.close()

func wait_marker(name: String) -> void:
	while not FileAccess.file_exists("res://" + name + ".json"):
		await get_tree().process_frame

func frames(count: int) -> void:
	for index in count: await get_tree().process_frame

func capture_canvas(screen: Control, window: Window) -> Image:
	await get_tree().process_frame
	RenderingServer.force_draw(false)
	var screenshot: Image = window.get_texture().get_image()
	var canvas = screen.canvas
	var top: Vector2 = canvas.global_position + canvas.origin()
	var side := int(canvas.zoom * 32.0)
	return screenshot.get_region(Rect2i(Vector2i(top.floor()), Vector2i(side, side)))

func run() -> void:
	get_tree().create_timer(90).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	var attempt = JSON.parse_string(FileAccess.get_file_as_string("res://artist-attempt.json"))
	AgentServer._token_cache = fixture.token
	var root := get_tree().root
	root.show()
	var window := Window.new()
	window.size = Vector2i(1280, 850)
	window.transient = true
	root.add_child(window)
	var host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme()
	window.add_child(host)
	host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	host.current_tab = 2
	var screen = host.animation
	screen.client.local_port = int(fixture.port)
	await screen.new_animation()
	await screen.edit_frame({"op":"runs", "layer":"layer_1", "runs":[[0, 0, 0]], "color":[255, 0, 0, 255]})
	assert(screen.client.revision == 1, screen.status.text)
	await screen.mcp.open()
	var chooser := visible_dialog(screen.mcp, SELECT)
	assert(chooser != null and not chooser.get_ok_button().disabled, screen.status.text)
	var choices := chooser.find_children("*", "OptionButton", true, false)
	assert(choices.size() == 1 and choices[0].item_count == 1)
	assert(choices[0].get_item_text(0).contains("Independent Sonic artist trial"))
	choices[0].select(0)
	chooser.get_ok_button().pressed.emit()
	while screen.client.busy: await get_tree().process_frame
	var consent := visible_dialog(screen.mcp, CONSENT)
	assert(consent != null, screen.status.text)
	var shown := str(consent.find_children("*", "TextEdit", true, false)[0].text)
	assert(shown.contains(screen.client.identity.document_id) and shown.contains("32 команды"))
	marker("native-prepared", {"identity":screen.client.identity, "revision":1})
	await wait_marker("mcp-prepared-checked")
	consent.get_ok_button().pressed.emit()
	while screen.client.busy: await get_tree().process_frame
	assert(not screen.mcp._timer.is_stopped(), screen.status.text)
	marker("native-approved")
	await wait_marker("mcp-offered")
	var expected_frames: Array = attempt.frames
	var deadline := Time.get_ticks_msec() + 10000
	while (screen.client.revision != 2 or screen._document.get("revision", -1) != 2 or
		screen._document.get("frames", []).size() != expected_frames.size() or screen._working or
		screen.client.busy or screen.mcp._client.busy) and Time.get_ticks_msec() < deadline:
		await get_tree().process_frame
	assert(screen.client.revision == 2 and screen._document.frames.size() == expected_frames.size(), screen.status.text)
	assert(screen._document.loop == attempt.loop)
	assert(screen._document.width == 32 and screen._document.height == 32)
	for frame_index in expected_frames.size():
		var expected = expected_frames[frame_index]
		var actual = screen.canvas.textures[frame_index].get_image()
		assert(actual.get_size() == Vector2i(32, 32))
		assert(screen._document.frames[frame_index].id == expected.id)
		assert(screen._document.frames[frame_index].name == expected.name)
		assert(screen._document.frames[frame_index].duration_ms == expected.duration_ms)
		for y in 32:
			for x in 32:
				var rgba: Array = attempt.palette[expected.rows[y][x]]
				assert(actual.get_pixel(x, y) == Color8(rgba[0], rgba[1], rgba[2], rgba[3]),
					"Pixel mismatch in %s at %d,%d" % [expected.id, x, y])
	marker("native-observed", {"client_revision":screen.client.revision,
		"document_revision":screen._document.revision, "frames":screen._document.frames.size(),
		"working":screen._working, "busy":screen.client.busy})
	await wait_marker("mcp-observed-checked")

	# Observe production playback advancing through every submitted frame.
	screen._select_frame(0)
	var playback_images: Array[Image] = []
	playback_images.resize(expected_frames.size())
	playback_images[0] = await capture_canvas(screen, window)
	screen.toggle_playback()
	var visited := {0:true}
	var previous := 0
	var playback_deadline := Time.get_ticks_msec() + 7000
	while visited.size() < expected_frames.size() and Time.get_ticks_msec() < playback_deadline:
		await get_tree().process_frame
		var current: int = screen.canvas.current_frame
		if current != previous:
			visited[current] = true
			assert(screen.frame_name.text == expected_frames[current].name,
				"Playback frame name did not follow the selected timeline row")
			assert(int(screen.duration.value) == expected_frames[current].duration_ms,
				"Playback duration did not follow the selected timeline row")
			playback_images[current] = await capture_canvas(screen, window)
		previous = current
	assert(visited.size() == expected_frames.size(), "Playback failed to visit every artist frame: " + str(visited))
	screen.stop_playback()
	for index in playback_images.size():
		assert(playback_images[index] != null, "Missing native viewport capture for frame %d" % index)
		assert(playback_images[index].save_png("res://native-playback-frame-%02d.png" % index) == OK)
	var ordered: Array = []
	for index in expected_frames.size(): ordered.append(index)
	marker("native-playback", {"visited":ordered, "loop":screen._document.loop,
		"durations_ms":screen._document.frames.map(func(frame): return frame.duration_ms)})
	await wait_marker("mcp-observed-checked")
	click_button(screen, REVOKE)
	while screen.client.busy: await get_tree().process_frame
	marker("native-revoked")
	await wait_marker("mcp-revoke-checked")
	var captured_frame: int = 2 if expected_frames.size() > 2 else 0
	screen._select_frame(captured_frame)
	await frames(3)
	RenderingServer.force_draw(false)
	var screenshot: Image = window.get_texture().get_image()
	var sample := Vector2i(-1, -1)
	var expected_color := Color.TRANSPARENT
	for y in 32:
		for x in 32:
			var rgba: Array = attempt.palette[expected_frames[captured_frame].rows[y][x]]
			if rgba[3] > 0:
				sample = Vector2i(x, y)
				expected_color = Color8(rgba[0], rgba[1], rgba[2], rgba[3])
				break
		if sample.x >= 0: break
	assert(sample.x >= 0, "Artist frame unexpectedly contains no visible pixels")
	var display_point: Vector2 = (
		screen.canvas.global_position + screen.canvas.origin()
		+ (Vector2(sample) + Vector2(0.5, 0.5)) * screen.canvas.zoom
	)
	assert(screenshot.get_pixelv(Vector2i(display_point)) == expected_color,
		"Native canvas screenshot does not show the selected artist frame")
	assert(screenshot.save_png(fixture.screenshot) == OK)
	window.hide()
	window.queue_free()
	await frames(4)
	print("ANIMATION_ARTIST_TRIAL_OK")
	get_tree().quit(0)
