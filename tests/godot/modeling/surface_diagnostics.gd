@tool
extends SceneTree
## Deterministic real native + packaged MCP regression; not provider acceptance.
var screen: Control
var window: Window
var fixture: Dictionary

func _initialize() -> void:
	call_deferred("run")

func mark(name: String, text: String = "ready") -> void:
	var file := FileAccess.open("res://" + name, FileAccess.WRITE)
	file.store_string(text)
	file.close()

func wait_for(name: String) -> void:
	var deadline := Time.get_ticks_msec() + 30000
	while not FileAccess.file_exists("res://" + name) and Time.get_ticks_msec() < deadline:
		await create_timer(.1).timeout
	assert(FileAccess.file_exists("res://" + name), "Missing test rendezvous: " + name)

func run() -> void:
	create_timer(55).timeout.connect(func(): quit(98))
	fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	window = Window.new()
	window.size = Vector2i(1440,900)
	root.add_child(window)
	screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await process_frame
	screen.port_selector.value = fixture.port
	var created: Dictionary = await screen.client.command("new",{
		"chat_id":"surface_test","name":"Coplanar diagnostic regression",
		"request_id":screen.client.request_id()})
	assert(created.get("ok",false),str(created))
	await screen.refresh()
	screen.chat_source = func(): return "surface_test"
	screen.consent.toggle.button_pressed = true
	mark("native-ready.marker")
	await wait_for("mcp-connection.marker")
	var connection := FileAccess.get_file_as_string("res://mcp-connection.marker").strip_edges()
	await screen.mcp.prepare(connection)
	assert(not screen.mcp._scope.is_empty(),screen.status.text)
	assert(not is_instance_valid(screen.mcp._dialog))
	await wait_for("mcp-batch.marker")
	var draft_id: String = screen.mcp._scope.draft_id
	var inspected: Dictionary = await screen.client.command("draft_state",{"draft_id":draft_id})
	assert(inspected.get("ok",false),str(inspected))
	var report: Dictionary = inspected.result.diagnostics
	mark("native-diagnostic.json",JSON.stringify(inspected))
	assert(report.valid and report.issues.size()==1,str(report))
	var issue: Dictionary = report.issues[0]
	assert(issue.code=="coplanar_surface_overlap" and issue.repair_applied==false)
	assert(issue.element_id=="a" and issue.other_element_id=="b")
	assert(issue.face=="left/-X" and issue.other_face=="left/-X",str(issue))
	assert(issue.face_space=="element" and issue.coordinate_space=="world",str(issue))
	var outward := Vector3(issue.normal[0],issue.normal[1],issue.normal[2])
	assert(outward.is_equal_approx(Vector3.LEFT) and is_equal_approx(issue.overlap_area,.5),str(issue))
	var before: Dictionary = await screen.client.command("state")
	assert(before.result.summary.elements==0,"Diagnosis must not accept a draft")
	mark("native-draft-checked.marker")
	await wait_for("mcp-offer.marker")
	while screen._working or screen.client.busy: await process_frame
	await screen.refresh()
	assert(screen._elements.size()==2 and screen.viewport.parts.get_child_count()==2)
	for part_id in ["a","b"]:
		for coordinate in screen._elements[part_id].position:
			assert(is_zero_approx(coordinate),"Diagnosis must not move geometry")
	assert(screen._elements.a.basis==screen._elements.b.basis)
	var undone: Dictionary = await screen.client.command("undo")
	assert(undone.get("ok",false) and undone.result.summary.elements==0,str(undone))
	var redone: Dictionary = await screen.client.command("redo")
	assert(redone.get("ok",false) and redone.result.summary.elements==2,str(redone))
	await screen.refresh()
	screen.viewport.fit(screen._state.summary.bounds)
	for _frame in 8:
		await process_frame
		await RenderingServer.frame_post_draw
	assert(screen.viewport.view.get_texture().get_image().save_png(fixture.viewport_screenshot)==OK)
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	mark("native-done.marker")
	screen.queue_free()
	window.queue_free()
	await process_frame
	print("MODELING_SURFACE_DIAGNOSTICS_NATIVE_OK")
	quit(0)
