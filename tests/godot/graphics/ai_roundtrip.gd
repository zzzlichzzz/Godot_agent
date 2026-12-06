@tool
extends EditorPlugin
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
	var file = FileAccess.open(path,FileAccess.WRITE); file.store_string(JSON.stringify(value)); file.close()
func wait_file(path):
	while not FileAccess.file_exists(path): await frames(1)
	return JSON.parse_string(FileAccess.get_file_as_string(path))
func run():
	print("GRAPHICS_AI_NATIVE_STAGE start")
	get_tree().create_timer(100).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window = Window.new(); window.size = Vector2i(1100,820); window.transient = true; root.add_child(window)
	var host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme(); window.add_child(host); host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); host.current_tab = 1
	await frames(6)
	var screen = host.graphics; screen.client.local_port = int(fixture.port)
	var created = await screen.client.request({"action":"new","request_id":"native_new","chat_id":"manual","name":"Synthetic staged native","width":4,"height":4})
	assert(created.ok,str(created)); screen.client.identity = created.result.identity; await screen.refresh()
	await screen.edit([{"op":"paint","layer":"layer_1","points":[[0,0]],"color":[255,0,0,255],"size":1}])
	print("GRAPHICS_AI_NATIVE_STAGE created")
	var connected = await wait_file("res://mcp_client.json")
	await screen.mcp.prepare(str(connected.connection_id)); await frames()
	print("GRAPHICS_AI_NATIVE_STAGE prepared")
	var consent: ConfirmationDialog
	for child in screen.mcp.get_children():
		if child is ConfirmationDialog and child.visible: consent = child
	assert(consent != null and consent.title.contains("пиксельный контекст"))
	assert(screen.publication.automatic_enabled, "File permission must not silently approve pixel transmission")
	consent.get_ok_button().pressed.emit(); await idle(screen)
	write("res://native-approved.json",{"identity":screen.client.identity})
	print("GRAPHICS_AI_NATIVE_STAGE approved")
	await wait_file("res://mcp_done.json")
	# Python completion does not imply that the poller's refresh has finished.
	await idle(screen)
	await screen.refresh(); assert(screen.client.revision == 2,screen.status.text)
	assert(screen._document.layers.size() == 6)
	assert(screen.canvas._texture.get_image().get_pixel(1,1) == Color8(20,60,200,255))
	assert(screen.canvas._texture.get_image().get_pixel(0,0) == Color.RED)
	await screen.history("undo"); assert(screen._document.layers.size() == 1)
	assert(screen.canvas._texture.get_image().get_pixel(0,0) == Color.RED)
	assert(screen.canvas._texture.get_image().get_pixel(1,1).a == 0)
	await screen.history("redo"); assert(screen._document.layers.size() == 6)
	await frames(4)
	assert(screen.layers.item_count == 6, "Native layers must display the applied draft")
	RenderingServer.force_draw(false)
	assert(window.get_viewport().get_texture().get_image().save_png(fixture.screenshot) == OK)
	write("res://native-verified.json",{"one_undo":true,"manual_preserved":true,"native_consent":true})
	await screen.mcp.revoke(); window.queue_free(); await frames()
	print("GRAPHICS_AI_NATIVE_STDIO_OK"); get_tree().quit(0)
