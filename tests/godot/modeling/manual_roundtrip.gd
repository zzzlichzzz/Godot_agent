@tool
extends EditorPlugin
## Scripted production-native/installed-HTTP scenario, not provider acceptance.
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("check_workspace")

func idle(screen):
	await process_frame
	while screen._working or screen.client.busy:
		await process_frame

func check_workspace():
	create_timer(45).timeout.connect(func(): quit(98))
	var window = Window.new()
	window.title = "Modeling isolated native test"
	window.size = Vector2i(1440,900)
	window.transient = true
	window.exclusive = true
	root.add_child(window)
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await process_frame
	screen.port_selector.value = int(fixture.port)
	await screen._new()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	var identity = screen.client.identity.duplicate(true)
	var operations = [
		{"op":"add","id":"body","name":"Корпус","type":"box","position":[0,.4,0],"geometry":{"size":[1.2,.6,.8]}},
		{"op":"add","id":"lid","name":"Отдельная крышка","type":"box","position":[0,.75,0],"geometry":{"size":[1.2,.1,.8]}}]
	for x in [-.5,.5]:
		for z in [-.3,.3]:
			operations.append({"op":"add","id":"leg%d" % operations.size(),"name":"Ножка","type":"box",
				"position":[x,.05,z],"geometry":{"size":[.1,.1,.1]}})
	await screen.edit(operations)
	assert(screen._elements.size()==6,screen.status.text)
	assert(screen.tree.get_root().get_child_count()==6)
	assert(screen.viewport.parts.get_child_count()==6)
	assert(absf(screen._state.summary.bounds.min[1])<.000001)
	assert(absf(screen._state.summary.bounds.max[1]-.8)<.000001)
	await screen._viewport_selection("lid")
	await process_frame
	# Actual numeric inspector control and apply signal, not a second executor.
	var spins = screen.inspector.find_children("*","SpinBox",true,false)
	assert(spins.size()>=3)
	spins[0].value = .05
	for button in screen.inspector.find_children("*","Button",true,false):
		if button.text == "Применить":
			button.pressed.emit()
			break
	await idle(screen)
	assert(absf(screen._elements.lid.position[0]-.05)<.000001,screen.status.text)
	var numeric_revision = screen.client.revision
	screen.viewport.fit(screen._state.summary.bounds)
	await process_frame
	await RenderingServer.frame_post_draw
	var gizmo = screen.viewport.gizmo
	assert(gizmo.enabled and gizmo._ends.size()==3)
	var press = InputEventMouseButton.new()
	press.button_index=MOUSE_BUTTON_LEFT; press.pressed=true; press.position=gizmo._ends[0]
	assert(gizmo.pointer(press))
	var move = InputEventMouseMotion.new()
	move.position=press.position+(gizmo._ends[0]-gizmo._origin).normalized()*15
	assert(gizmo.pointer(move))
	assert(screen.client.revision==numeric_revision)
	assert(absf(screen._elements.lid.position[0]-.05)<.000001)
	var release = InputEventMouseButton.new()
	release.button_index=MOUSE_BUTTON_LEFT; release.pressed=false; release.position=move.position
	assert(gizmo.pointer(release))
	await idle(screen)
	assert(screen.client.revision==numeric_revision+1,screen.status.text)
	var dragged_x = screen._elements.lid.position[0]
	assert(dragged_x>.05)
	await screen._history("undo")
	assert(absf(screen._elements.lid.position[0]-.05)<.000001)
	await screen._history("redo")
	assert(absf(screen._elements.lid.position[0]-dragged_x)<.000001)
	assert(screen.client.identity==identity)
	# Reads cannot advance the revision authorizing edits before a full refresh.
	var shown_revision = screen.client.revision
	var other = load("res://addons/godot_agent/editor/native/modeling/client.gd").new()
	window.add_child(other)
	await process_frame
	other.local_port=int(fixture.port)
	other.identity=identity.duplicate(true)
	other.revision=shown_revision
	var changed = await other.command("batch",{"operations":[{"op":"rename","name":"Сундук из второго клиента"}]})
	assert(changed.get("ok",false),str(changed))
	var observed = await screen.client.command("state")
	assert(observed.get("ok",false),str(observed))
	assert(int(observed.result.summary.revision)==shown_revision+1)
	if screen.client.revision!=shown_revision:
		push_error("A read authorized edits against an undisplayed revision")
		window.queue_free()
		await process_frame
		quit(34)
		return
	await screen.refresh()
	assert(screen.client.revision==shown_revision+1,screen.status.text)
	assert(screen._state.summary.name=="Сундук из второго клиента")
	other.queue_free()
	# Close the view without discarding its journaled recovery, then reopen it.
	screen.queue_free()
	await process_frame
	var recovered = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	window.add_child(recovered)
	recovered.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await process_frame
	recovered.port_selector.value=int(fixture.port)
	await recovered._connect_server()
	assert(recovered._recoverable.size()==1)
	await recovered._recover()
	assert(recovered._elements.size()==6,recovered.status.text)
	assert(recovered._elements.has("lid"))
	assert(recovered.client.identity.session_id!=identity.session_id)
	assert(absf(recovered._elements.lid.position[0]-dragged_x)<.000001)
	for frame in range(4):
		await process_frame
		await RenderingServer.frame_post_draw
	var image = recovered.viewport.view.get_texture().get_image()
	var at = Vector2i(recovered.viewport.camera.unproject_position(Vector3(0,.4,0)))
	var body_color = image.get_pixelv(at)
	print("MODELING_VIEWPORT=",JSON.stringify({"size":[image.get_width(),image.get_height()],
		"camera":str(recovered.viewport.camera.global_transform),"body_pixel":str(body_color),
		"at":str(at),"current":recovered.viewport.view.get_camera_3d()==recovered.viewport.camera}))
	assert(image.save_png(fixture.viewport_screenshot)==OK)
	if Vector3(body_color.r-.09,body_color.g-.11,body_color.b-.14).length()<=.05:
		push_error("Body is not visibly rendered")
		quit(31)
		return
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	recovered.queue_free()
	window.queue_free()
	recovered = null
	await process_frame
	await process_frame
	print("MODELING_NATIVE_HTTP_ROUNDTRIP_OK")
	quit(0)
