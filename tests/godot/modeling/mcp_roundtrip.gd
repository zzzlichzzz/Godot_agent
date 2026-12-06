@tool
extends EditorPlugin
## Real external MCP calls rendezvous with native context consent and auto-apply.
## Only private, fixed phase markers are read; model/project data is never code.
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame
var _connection: Dictionary
var _window: Window
var _screen: Control

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree() -> void:
	root.show()
	call_deferred("run")

func frames(count: int = 5) -> void:
	for _i in count: await process_frame

func evidence(stage: String, extra: Dictionary = {}) -> void:
	var file := FileAccess.open(_connection["evidence"],FileAccess.WRITE)
	file.store_string(JSON.stringify({"stage":stage,"details":extra},"  "))
	file.close()
	print("MCP_NATIVE_STAGE=" + stage)

func wait_marker(name: String) -> bool:
	var path: String = _connection["control"].path_join(name + ".marker")
	var deadline := Time.get_ticks_msec() + 240000
	while not FileAccess.file_exists(path) and Time.get_ticks_msec() < deadline:
		await create_timer(0.1).timeout
	if FileAccess.file_exists(path): return true
	push_error("External MCP rendezvous timed out: " + name)
	evidence("FAILED",{"reason":"marker timeout","marker":name})
	_window.queue_free()
	await frames()
	quit(51)
	return false

func check(condition: bool, message: String) -> bool:
	if condition: return true
	push_error(message)
	evidence("FAILED",{"reason":message})
	_window.queue_free()
	await frames()
	quit(52)
	return false

func check_four_feet() -> bool:
	# Pin M06 before the external model acts: body/lid + four feet + two bands.
	var nodes: Dictionary = _screen.viewport._nodes
	for id in ["body","lid","leg_fl","leg_fr","leg_bl","leg_br","band_left","band_right"]:
		if not await check(nodes.has(id),"Missing independently editable M06 part: "+id): return false
	var first: AABB = nodes.leg_fl.get_aabb()
	var foot_size := first.size
	var center := first.get_center()
	if not await check(absf(center.x)>.05 and absf(center.z)>.05,"Four feet must occupy four distinct symmetric corners"): return false
	var signs := {"leg_fl":Vector2(-1,-1),"leg_fr":Vector2(1,-1),"leg_bl":Vector2(-1,1),"leg_br":Vector2(1,1)}
	for id in signs:
		# Native meshes are world-baked; measure actual ArrayMesh bounds, not labels.
		var aabb: AABB = nodes[id].get_aabb()
		var actual := aabb.get_center()
		var expected := Vector3(signs[id].x*absf(center.x),center.y,signs[id].y*absf(center.z))
		if not await check(actual.distance_to(expected)<=.001 and aabb.size.distance_to(foot_size)<=.001 and absf(aabb.position.y)<=.001,"M06 symmetric grounded foot oracle failed: "+id): return false
	return true

func run() -> void:
	_connection = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = _connection["token"]
	_window = Window.new()
	_window.size = Vector2i(1440,900)
	_window.transient = true
	_window.exclusive = true
	root.add_child(_window)
	_screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	_window.add_child(_screen)
	_screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_screen.port_selector.value = _connection["port"]
	await frames()
	var created: Dictionary = await _screen.client.command("new",{
		"chat_id":"mcp_acceptance","name":"Сундук через настоящий MCP","request_id":_screen.client.request_id()})
	if not await check(created.get("ok",false),"Native working session creation failed: " + JSON.stringify(created)): return
	await _screen.refresh()
	_screen.chat_source = func(): return "mcp_acceptance"
	_screen.consent.toggle.button_pressed = true
	evidence("WAITING_CONNECTION")
	if not await wait_marker("connection"): return
	var id := FileAccess.get_file_as_string(_connection["control"].path_join("connection.marker")).strip_edges()
	await _screen.mcp.prepare(id)
	if not await check(not _screen.mcp._scope.is_empty(),"Native MCP exact-context preview failed"): return
	if not await check(not is_instance_valid(_screen.mcp._dialog),"No-prompts mode opened an MCP consent dialog"): return
	evidence("APPROVED")
	if not await wait_marker("offer"): return
	# Only external MCP can finish the draft. No native accept action is called.
	var refresh_deadline := Time.get_ticks_msec() + 10000
	while _screen.client.revision < 1 and Time.get_ticks_msec() < refresh_deadline:
		await create_timer(.1).timeout
	if not await check(_screen.client.revision==1,"MCP completion did not refresh the native workspace"): return
	var state: Dictionary = await _screen.client.command("state")
	if not await check(not is_instance_valid(_screen.ai._preview_node),"Automatic completion opened an acceptance dialog"): return
	_screen.viewport.fit(state["result"]["summary"]["bounds"])
	await frames(12)
	RenderingServer.force_draw()
	_screen.viewport.view.get_texture().get_image().save_png(_connection["model_image"])
	_window.get_viewport().get_texture().get_image().save_png(_connection["preview_image"])
	var summary: Dictionary = state["result"]["summary"]
	if not await check(summary["elements"]==8,"Expected eight independently editable MCP chest parts"): return
	var bounds: Dictionary = summary["bounds"]
	var dimensions: Array = bounds["size"]
	if not await check(absf(dimensions[0]-1.2)<=0.001 and absf(dimensions[1]-.8)<=0.001 and
		absf(dimensions[2]-.8)<=0.001 and absf(bounds["min"][1])<=0.001,"MCP chest dimension oracle failed"): return
	if not await check_four_feet(): return
	var undo: Dictionary = await _screen.client.command("undo")
	if not await check(undo.get("ok",false) and undo["result"]["summary"]["elements"]==0,"Automatic application was not one undo"): return
	await _screen.client.command("redo")
	await _screen.refresh()
	await _screen.edit([{"op":"transform","ids":["lid"],"kind":"translate","space":"world","value":[0,.015,0]}])
	var fields := ["id","type","name","parent","position","basis","pivot","geometry","material","visible","locked"]
	var before: Dictionary = await _screen.client.command("read",{"query":{"view":"elements","fields":fields,"offset":0,"limit":100}})
	_screen._selection = ["band_left","band_right"]
	await _screen.mcp.prepare(id)
	if not await check(not is_instance_valid(_screen.mcp._dialog),"Second MCP cycle asked permission again"): return
	evidence("BANDS_APPROVED")
	var revision := int(_screen.client.revision)
	if not await wait_marker("offer_bands"): return
	refresh_deadline = Time.get_ticks_msec() + 10000
	while _screen.client.revision <= revision and Time.get_ticks_msec() < refresh_deadline:
		await create_timer(.1).timeout
	if not await check(_screen.client.revision==revision+1,"Selected-bands completion was not refreshed"): return
	var after: Dictionary = await _screen.client.command("read",{"query":{"view":"elements","fields":fields,"offset":0,"limit":100}})
	var map: Dictionary = {}
	for row in after["result"]["items"]: map[row["id"]] = row
	for row in before["result"]["items"]:
		if row["id"] not in ["band_left","band_right"]:
			if not await check(row==map[row["id"]],"Selected-only MCP edit altered another part"): return
		else:
			if not await check(row["geometry"]!=map[row["id"]]["geometry"],"MCP band geometry did not change"): return
	await _screen.client.command("undo")
	var undone: Dictionary = await _screen.client.command("read",{"query":{"view":"elements","fields":fields,"offset":0,"limit":100}})
	if not await check(undone["result"]["items"]==before["result"]["items"],"One-step bands undo did not preserve the manual lid edit"): return
	await _screen.client.command("redo")
	await _screen.refresh()
	var plan: Dictionary = await _screen.client.command("publish_prepare",{"path":"res://models/mcp_chest/chest.gamodel.json"})
	if not await check(plan.get("ok",false),"MCP-result source+scene prepare failed"): return
	await _screen.publication.show_preview(plan["result"])
	if not await check(not FileAccess.file_exists("res://models/mcp_chest/chest.tscn"),"Preview wrote game files"): return
	await _screen.publication._decide(plan["result"],true)
	var packed = ResourceLoader.load("res://models/mcp_chest/chest.tscn","PackedScene",ResourceLoader.CACHE_MODE_IGNORE)
	if not await check(packed is PackedScene,"Published MCP scene did not load in Godot"): return
	var model = packed.instantiate()
	if not await check(model is Node3D,"Published MCP scene is not instantiable"): return
	model.free()
	model = null
	packed = null
	# Wait for the real bounded grant to expire; no clock/authority double renews it.
	var old_ticket: String = _screen.mcp._scope["ticket_id"]
	var old_deadline: int = _screen.mcp._deadline
	evidence("WAITING_AUTOMATIC_RENEWAL")
	var renewal_deadline := Time.get_ticks_msec() + 125000
	while (_screen.mcp._scope["ticket_id"] == old_ticket or _screen.mcp._deadline <= old_deadline) and Time.get_ticks_msec() < renewal_deadline:
		await create_timer(.1).timeout
	if not await check(_screen.mcp._scope["ticket_id"] != old_ticket and _screen.mcp._deadline > old_deadline,"MCP did not renew unattended after real expiry"): return
	if not await check(not is_instance_valid(_screen.mcp._dialog),"Automatic renewal asked permission"): return
	await _screen.mcp.revoke()
	evidence("DONE",{"parts":8,"four_symmetric_feet":true,"dimensions":dimensions,"minimum_y":bounds["min"][1],
		"images_sent":false,"one_step_undo":true,"manual_lid_preserved":true,"scene_loaded":true,"automatic_apply":true,"no_context_dialogs":true,"automatic_renewal":true})
	_window.exclusive = false
	_window.hide()
	root.show()
	root.grab_focus()
	await frames(8)
	_window.queue_free()
	_screen = null
	await frames(10)
	print("MODELING_REAL_EXTERNAL_MCP_OK")
	quit()
