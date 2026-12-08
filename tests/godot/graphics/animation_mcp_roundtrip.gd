@tool
extends EditorPlugin
## Production consent dialogs and automatic refresh against the packaged MCP client.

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

func run() -> void:
	get_tree().create_timer(68).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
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
	assert(choices[0].get_item_text(0).contains("Packaged animation acceptance"))
	choices[0].select(0)
	chooser.get_ok_button().pressed.emit()
	while screen.client.busy:
		await get_tree().process_frame
	var consent := visible_dialog(screen.mcp, CONSENT)
	assert(consent != null, screen.status.text)
	var shown := str(consent.find_children("*", "TextEdit", true, false)[0].text)
	assert(shown.contains(screen.client.identity.document_id) and shown.contains("32 команды"))
	marker("native-prepared", {"identity": screen.client.identity, "revision":1})
	await wait_marker("mcp-prepared-checked")
	consent.get_ok_button().pressed.emit()
	while screen.client.busy:
		await get_tree().process_frame
	assert(not screen.mcp._timer.is_stopped(), screen.status.text)
	marker("native-approved")
	await wait_marker("mcp-offered")
	var deadline := Time.get_ticks_msec() + 8000
	while (screen.client.revision != 2 or screen._document.get("revision", -1) != 2 or
		screen._document.get("frames", []).size() != 2 or screen._working or screen.client.busy or
		screen.mcp._client.busy) and Time.get_ticks_msec() < deadline:
		await get_tree().process_frame
	marker("native-observed", {"client_revision":screen.client.revision,
		"document_revision":screen._document.get("revision", -1),
		"frames":screen._document.get("frames", []).size(), "working":screen._working,
		"busy":screen.client.busy, "mcp_revision":screen.mcp._client.revision,
		"status":screen.status.text})
	await wait_marker("mcp-observed-checked")
	assert(screen.client.revision == 2 and screen._document.frames.size() == 2, screen.status.text)
	assert(screen._document.frames[1].duration_ms == 170)
	assert(screen.canvas._texture.get_image().get_pixel(0, 0) == Color.RED)
	assert(screen.canvas.textures[1].get_image().get_pixel(3, 2) == Color8(20, 60, 200, 255))
	await screen.history("undo")
	assert(screen._document.frames.size() == 1 and screen.client.revision == 3, screen.status.text)
	assert(screen.canvas._texture.get_image().get_pixel(0, 0) == Color.RED)
	await screen.history("redo")
	assert(screen._document.frames.size() == 2 and screen.client.revision == 4, screen.status.text)
	click_button(screen, REVOKE)
	while screen.client.busy:
		await get_tree().process_frame
	marker("native-revoked")
	await wait_marker("mcp-revoke-checked")
	RenderingServer.force_draw(false)
	assert(window.get_texture().get_image().save_png(fixture.screenshot) == OK)
	window.hide()
	window.queue_free()
	for index in 4: await get_tree().process_frame
	print("ANIMATION_PACKAGED_NATIVE_MCP_OK")
	get_tree().quit(0)
