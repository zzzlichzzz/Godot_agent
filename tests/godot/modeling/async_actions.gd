@tool
extends EditorPlugin
## Actual native controls/HTTP/MCP with explicit completion, not model/provider acceptance.
signal assignment_returned
var host: Control
var screen: Control
var window: Window
var fixture: Dictionary
var assignment: Dictionary = {}
var observations: Dictionary = {}
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

class FaultClient extends "res://addons/godot_agent/editor/native/modeling/client.gd":
	var fail_view := ""
	var stale_view := ""
	func command(action: String, extra: Dictionary = {}) -> Dictionary:
		if action == "read" and extra.get("query",{}).get("view","") == fail_view:
			return {"ok":false,"kind":"unavailable","message":"Injected selection/read outage"}
		var answer: Dictionary = await super.command(action,extra)
		if action == "read" and extra.get("query",{}).get("view","") == stale_view and answer.get("ok",false):
			answer.result.revision = -1
		return answer

class UnavailableContextClient extends "res://addons/godot_agent/editor/native/modeling/client.gd":
	func post(_path: String, _args: Dictionary, _seconds: float = 30.0) -> Dictionary:
		return {"ok":false,"kind":"unavailable","message":"Injected context failure; no provider call"}

class ExpiredApprovalClient extends "res://addons/godot_agent/editor/native/modeling/client.gd":
	var expired_at := Time.get_unix_time_from_system()-1.0
	func request(args: Dictionary) -> Dictionary:
		assert(args.action=="mcp_decision" and args.approved)
		return {"ok":true,"result":{"status":"approved","expires_at":expired_at}}

func _enter_tree() -> void:
	root.show()
	call_deferred("run")

func mark(name: String, text: String = "ready") -> void:
	var file := FileAccess.open("res://"+name,FileAccess.WRITE)
	file.store_string(text); file.close()

func wait_for(name: String) -> void:
	var deadline := Time.get_ticks_msec()+30000
	while not FileAccess.file_exists("res://"+name) and Time.get_ticks_msec()<deadline:
		await process_frame
	assert(FileAccess.file_exists("res://"+name),"Missing rendezvous: "+name)

func assign() -> void:
	assignment.clear()
	var answer: Variant = await host._links.bind_texture("res://fixture.png",null)
	assignment["answer"] = answer
	assignment_returned.emit()

func assignment_dialog() -> ConfirmationDialog:
	for child in host.get_children():
		if child is ConfirmationDialog and child.title == "Назначить текстуру модели" and not child.is_queued_for_deletion():
			return child
	return null

func finish_assignment(approved: bool) -> Variant:
	var dialog := assignment_dialog()
	assert(dialog != null,"Assignment must show actual native consent")
	if approved: dialog.get_ok_button().pressed.emit()
	else: dialog.get_cancel_button().pressed.emit()
	if not assignment.has("answer"): await assignment_returned
	return assignment["answer"]

func whole_action() -> void:
	var completed: Array = []
	host._links.texture_bound.connect(func(value): completed.append(value))
	assign()
	var waiting_for_decision := not assignment.has("answer")
	var answer: Variant = await finish_assignment(true)
	print("ASYNC_COMPLETION=",JSON.stringify({"awaited_consent":waiting_for_decision,
		"answer":answer,"working":screen._working,"transport_busy":screen.client.busy}))
	assert(waiting_for_decision and answer is Dictionary,"PNG action returned before confirmation/whole-action completion")
	assert(answer.get("ok",false) and answer.get("phase")=="ready",str(answer))
	assert(completed==[answer],"Completion must be observable exactly once")
	assert(not screen._working and not screen.client.busy)
	assert(screen.inspector._row.id=="body" and screen.viewport.gizmo.enabled)
	var material: String = screen._elements.body.material
	assert(screen._materials[material].texture.path=="res://fixture.png")
	assert(screen.viewport._nodes.body.material_override.albedo_texture is ImageTexture)
	assert(screen.viewport._nodes.body.material_override.albedo_texture.get_image().get_pixel(0,0).r>.98)
	var revision: int = screen.client.revision
	# No sleeps or idle heuristics between these actions: await is the completion boundary.
	var second: Dictionary = await screen.edit([{"op":"set","id":"body","changes":{"name":"After PNG"}}])
	var third: Dictionary = await screen.edit([{"op":"set","id":"body","changes":{"position":[.1,.5,0]}}])
	assert(second.ok and third.ok and screen.client.revision==revision+2,str([second,third]))
	assert(screen.inspector._row.name=="After PNG" and screen.viewport.gizmo.enabled)
	assert(screen._elements.body.position[0]==.1)
	observations["back_to_back"] = [answer,second,third]
	# An overlapping user action is an observable refusal, never a queue/retry/drop.
	var busy_result: Array = []
	var on_busy := func(value):
		if value and busy_result.is_empty():
			busy_result.append(await screen.edit([{"op":"rename","name":"MUST NOT RUN"}]))
	screen.client.busy_changed.connect(on_busy)
	var allowed: Dictionary = await screen.edit([{"op":"set","id":"body","changes":{"name":"Allowed"}}])
	screen.client.busy_changed.disconnect(on_busy)
	assert(allowed.ok and busy_result.size()==1)
	assert(not busy_result[0].ok and busy_result[0].kind=="unavailable",str(busy_result))
	assert(screen._state.summary.name!="MUST NOT RUN")
	# Actual selection handlers must refuse visibly too, not silently drop clicks.
	var refused_selection: Array = []
	var selection_completed: Array = []
	var selection_signal := func(answer):
		if answer.phase=="selection": selection_completed.append(answer)
	var selection_overlap := func(value):
		if value and refused_selection.is_empty():
			refused_selection.append(await screen._viewport_selection("must_not_select"))
			refused_selection.append(await screen._tree_selection())
	var before_selection: Array = screen._selection.duplicate()
	screen.action_completed.connect(selection_signal)
	screen.client.busy_changed.connect(selection_overlap)
	var selected_edit: Dictionary = await screen.edit([{"op":"set","id":"body","changes":{"name":"Selection retained"}}])
	screen.client.busy_changed.disconnect(selection_overlap)
	assert(selected_edit.ok and refused_selection.size()==2,str(refused_selection))
	for refused in refused_selection:
		assert(refused is Dictionary and not refused.ok and refused.kind=="unavailable" and refused.phase=="selection",str(refused))
		assert(not refused.applied)
	assert(selection_completed==refused_selection and screen._selection==before_selection)
	screen._building = true
	await screen._tree_selection()
	screen._building = false
	assert(selection_completed==refused_selection,"Programmatic tree building is not a refused user action")
	screen.action_completed.disconnect(selection_signal)
	observations["busy_selection_refusals"] = refused_selection
	var transport_busy: Dictionary = {}
	var transport_probe := func(value):
		if value and transport_busy.is_empty():
			transport_busy.merge(await screen.client.post("/modeling/manual",{"action":"list"}))
	screen.client.busy_changed.connect(transport_probe)
	await screen.refresh()
	screen.client.busy_changed.disconnect(transport_probe)
	assert(not transport_busy.ok and transport_busy.kind=="unavailable",str(transport_busy))
	observations["busy_refusal"] = busy_result[0]
	# Cancel and stale displayed consent make no effect, and return a visible error.
	revision = screen.client.revision
	assign()
	var overlapping: Dictionary = await host._links.bind_texture("res://must-not-bind.png",null)
	assert(not overlapping.ok and overlapping.kind=="unavailable" and not assignment.has("answer"))
	var cancelled: Dictionary = await finish_assignment(false)
	assert(not cancelled.ok and cancelled.kind=="denied" and cancelled.phase=="cancelled",str(cancelled))
	assert(screen.client.revision==revision)
	assign()
	await screen.edit([{"op":"set","id":"body","changes":{"name":"Changed while dialog open"}}])
	revision = screen.client.revision
	var stale: Dictionary = await finish_assignment(true)
	assert(not stale.ok and stale.kind=="stale_plan",str(stale))
	assert(screen.client.revision==revision)
	observations["cancelled"] = cancelled; observations["stale"] = stale
	# Controlled transport faults test completion semantics, not a simulated live acceptance.
	var original: Node = screen.client
	var fault := FaultClient.new()
	window.add_child(fault)
	fault.identity = original.identity.duplicate(true); fault.revision = original.revision; fault.local_port = original.local_port
	screen.client = fault
	fault.fail_view = "placements"
	var failed_selection: Dictionary = await screen.edit([{"op":"set","id":"body","changes":{"name":"Committed before read failure"}}])
	assert(not failed_selection.ok and failed_selection.applied and failed_selection.phase=="selection",str(failed_selection))
	assert(not screen._working and not fault.busy and not screen.viewport.gizmo.enabled)
	assert(screen.status.text.contains("Подключение и черновики"),screen.status.text)
	fault.fail_view = ""; fault.stale_view = "placements"
	var stale_selection: Dictionary = await screen.refresh()
	assert(not stale_selection.ok and stale_selection.kind=="stale_plan" and stale_selection.phase=="selection",str(stale_selection))
	fault.stale_view = ""; fault.fail_view = "materials"
	var failed_refresh: Dictionary = await screen.refresh()
	assert(not failed_refresh.ok and failed_refresh.phase=="refresh",str(failed_refresh))
	fault.fail_view = ""
	var recovered: Dictionary = await screen.refresh()
	assert(recovered.ok and screen.inspector._row.name=="Committed before read failure" and screen.viewport.gizmo.enabled,str(recovered))
	observations["faults"] = [failed_selection,stale_selection,failed_refresh]
	original.identity = fault.identity.duplicate(true); original.revision = fault.revision
	screen.client = original; fault.queue_free()

func indexed_texture_action() -> void:
	var geometry := {"vertices":[
		{"id":"v0","position":[0,0,0]}, {"id":"v1","position":[1,0,0]}, {"id":"v2","position":[1,0,1]},
		{"id":"v3","position":[0,0,1]}, {"id":"v4","position":[2,0,0]}, {"id":"v5","position":[2,0,1]}],
		"faces":[
			{"id":"left","material":"default","uv_island":"island","corners":[
				{"id":"c0","vertex":"v0","uv":[0.125,0.25]}, {"id":"c1","vertex":"v1","uv":[0.5,0.25]},
				{"id":"c2","vertex":"v2","uv":[0.5,0.75]}, {"id":"c3","vertex":"v3","uv":[0.125,0.75]}]},
			{"id":"right","material":"brass","uv_island":"island","corners":[
				{"id":"c4","vertex":"v1","uv":[0.5,0.25]}, {"id":"c5","vertex":"v4","uv":[0.875,0.25]},
				{"id":"c6","vertex":"v5","uv":[0.875,0.75]}, {"id":"c7","vertex":"v2","uv":[0.5,0.75]}]}],
		"uv_islands":[{"id":"island","faces":["left","right"]}]}
	var created: Dictionary = await screen.edit([
		{"op":"upgrade_schema","version":5},
		{"op":"material_add","material":{"id":"brass","name":"Brass","color":[0.8,0.5,0.2,1],"metallic":0.7,"roughness":0.3}},
		{"op":"add","id":"body","type":"mesh","geometry":geometry}])
	assert(created.ok,str(created))
	await screen._viewport_selection("body")
	var authored_uv: Dictionary = await screen.client.command("read",{"query":{"view":"topology",
		"ids":["body"],"component":"corners","offset":0,"limit":100}})
	assert(authored_uv.ok and authored_uv.result.items.size()==8,str(authored_uv))
	var face_choice: OptionButton = screen.inspector.find_child("MeshMaterial",true,false)
	assert(face_choice is OptionButton and face_choice.item_count==2)
	var default_color: ColorPickerButton = screen.inspector.find_child("MaterialColor",true,false)
	assert(default_color is ColorPickerButton)
	var default_red := default_color.color.r
	face_choice.select(1)
	face_choice.item_selected.emit(1)
	assert(screen.inspector.texture_material_id()=="brass")
	var brass_color: ColorPickerButton = screen.inspector.find_child("MaterialColor",true,false)
	assert(brass_color is ColorPickerButton and is_equal_approx(brass_color.color.r,0.8))
	face_choice.select(0)
	face_choice.item_selected.emit(0)
	assert(screen.inspector.texture_material_id()=="default")
	default_color = screen.inspector.find_child("MaterialColor",true,false)
	assert(default_color is ColorPickerButton and is_equal_approx(default_color.color.r,default_red))
	face_choice.select(1)
	face_choice.item_selected.emit(1)
	assert(screen.inspector.texture_material_id()=="brass")
	var before: int = screen.client.revision
	assign()
	var cancelled: Dictionary = await finish_assignment(false)
	assert(not cancelled.ok and cancelled.phase=="cancelled" and screen.client.revision==before,str(cancelled))
	assign()
	await screen.edit([{"op":"set","id":"body","changes":{"name":"Changed while approval open"}}])
	before = screen.client.revision
	var stale: Dictionary = await finish_assignment(true)
	assert(not stale.ok and stale.kind=="stale_plan" and screen.client.revision==before,str(stale))
	assign()
	var answer: Variant = await finish_assignment(true)
	assert(answer is Dictionary and answer.get("ok",false) and answer.get("phase")=="ready",str(answer))
	assert(screen._elements.body.get("material",null)==null,"Indexed mesh must keep face materials, not a whole-element material")
	var material_id: String = screen.inspector.texture_material_id()
	assert(material_id=="brass",material_id)
	assert(screen._materials.brass.texture.path=="res://fixture.png" and screen._materials.default.get("texture")==null,str(screen._materials))
	var resulting_uv: Dictionary = await screen.client.command("read",{"query":{"view":"topology",
		"ids":["body"],"component":"corners","offset":0,"limit":100}})
	assert(resulting_uv.ok and resulting_uv.result.items==authored_uv.result.items,
		"Texture assignment must retain authored topology and per-corner UV")
	var rendered: StandardMaterial3D = screen.viewport._nodes.body.mesh.surface_get_material(1)
	assert(rendered.albedo_texture is ImageTexture and rendered.albedo_texture.get_image().get_pixel(0,0).r>.98)
	assert(screen.viewport._nodes.body.mesh.surface_get_material(0).albedo_texture==null)
	var undone: Dictionary = await screen.client.command("undo")
	assert(undone.get("ok",false),str(undone))
	assert(await screen.refresh(),"Indexed texture undo refresh failed")
	assert(screen.inspector.texture_material_id()=="brass")
	assert(screen._materials.brass.get("texture") == null,str(screen._materials.brass))
	var redone: Dictionary = await screen.client.command("redo")
	assert(redone.get("ok",false),str(redone))
	assert(await screen.refresh(),"Indexed texture redo refresh failed")
	assert(screen.inspector.texture_material_id()=="brass")
	assert(screen._materials.brass.texture.path=="res://fixture.png",str(screen._materials.brass))
	observations["indexed_texture"] = {"cancelled":cancelled,"stale":stale,"assigned":answer}

func budgets() -> void:
	# No provider exists/executes: this local idle snapshot must not invent usage.
	var ai: Dictionary = screen.ai.budget_status()
	assert(ai.state=="idle" and ai.remaining_rounds==null and ai.remaining_seconds==null,str(ai))
	assert(screen.ai._budget_label.text.contains("недоступ"))
	# A new, failed context preparation must not reuse elapsed time from an old cycle.
	# This deterministic failure never calls /chat or any external provider.
	var original_client: Node = screen.ai.client
	var unavailable := UnavailableContextClient.new(); window.add_child(unavailable)
	screen.ai.client = unavailable
	screen.ai._started_at = Time.get_ticks_msec()-5000; screen.ai._elapsed = 5.0
	await screen.ai._prepare("Synthetic failure, no context leaves this fixture")
	var failed_ai: Dictionary = screen.ai.budget_status()
	assert(failed_ai.state=="failed" and failed_ai.elapsed_local_seconds==0.0,str(failed_ai))
	assert(failed_ai.remaining_rounds==null and failed_ai.remaining_seconds==null,str(failed_ai))
	screen.ai.client = original_client; unavailable.queue_free()
	var pending: Dictionary = screen.mcp.budget_status()
	assert(pending.remaining_commands==null and pending.remaining_seconds==null,str(pending))
	await wait_for("mcp-connection.marker")
	var connection := FileAccess.get_file_as_string("res://mcp-connection.marker").strip_edges()
	screen.chat_source = func(): return "manual"
	screen.consent.toggle.button_pressed = true
	await screen.mcp.prepare(connection)
	var active: Dictionary = screen.mcp.budget_status()
	assert(active.status=="approved" and active.remaining_commands==null,str(active))
	assert(active.remaining_seconds>0 and active.remaining_seconds<=120,str(active))
	assert(screen.mcp._budget_label.text.contains("remaining_commands"))
	var original_deadline: int = screen.mcp._deadline
	# Same ticket replay must use the server deadline, never restart another local 120s.
	await screen.mcp.decide(true)
	assert(screen.mcp._deadline<=original_deadline+1000)
	mark("mcp-approved.marker")
	await wait_for("mcp-budget-checked.marker")
	var exhausted_not_observable: Dictionary = screen.mcp.budget_status()
	assert(exhausted_not_observable.remaining_commands==null,"Native must not guess MCP usage")
	await screen.mcp.revoke()
	var revoked: Dictionary = screen.mcp.budget_status()
	assert(revoked.status=="revoked" and revoked.remaining_commands==null,str(revoked))
	mark("mcp-revoked.marker")
	await wait_for("mcp-done.marker")
	# Synthetic presentation regression only: no real lease renewal/provider call.
	var real_client: Node = screen.client
	var expired_client := ExpiredApprovalClient.new(); window.add_child(expired_client)
	screen.client = expired_client
	var replayed: Dictionary = await screen.mcp.decide(true)
	var expired: Dictionary = screen.mcp.budget_status()
	assert(replayed.ok and expired.status=="approved" and expired.local_state=="expired_locally",str(expired))
	assert(expired.remaining_seconds==0.0 and expired.remaining_commands==null)
	assert(expired.expires_at==expired_client.expired_at and screen.mcp._timer.is_stopped())
	assert(screen.status.text.contains("не действует") and screen.status.text.contains("нов"),screen.status.text)
	assert(not screen.status.text.contains("Готовый результат применится"),screen.status.text)
	screen.client = real_client; expired_client.queue_free()
	observations["budget"] = {"idle_ai":ai,"failed_ai":failed_ai,"before_consent":pending,"approved":active,"after_external_commands":exhausted_not_observable,"revoked":revoked,"synthetic_expired_replay":expired}

func run() -> void:
	create_timer(60).timeout.connect(func(): quit(98))
	fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	window = Window.new(); window.size = Vector2i(1440,900); window.transient = true; window.exclusive = true; root.add_child(window)
	host = load("res://addons/godot_agent/editor/native/workbench.gd").new()
	host.theme = EditorInterface.get_editor_theme()
	window.add_child(host); host.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	screen = host.modeling
	screen.port_selector.value = fixture.port
	await screen._new()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	observations["case"] = OS.get_environment("GODOT_AGENT_ASYNC_CASE")
	if observations.case != "indexed_texture":
		await screen.edit([{"op":"add","id":"body","type":"box","position":[0,.5,0]}])
		await screen._viewport_selection("body")
	mark("native-ready.marker")
	await wait_for("fixture-ready.marker")
	if observations.case == "budget": await budgets()
	elif observations.case == "indexed_texture": await indexed_texture_action()
	else: await whole_action()
	screen.viewport.fit(screen._state.summary.bounds)
	await process_frame
	await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	observations["complete"] = true
	mark("async-evidence.json",JSON.stringify(observations,"  "))
	window.exclusive = false; root.show(); window.hide(); root.grab_focus()
	for frame in 8: await process_frame
	window.queue_free()
	for frame in 8: await process_frame
	print("MODELING_ASYNC_ACTIONS_OK")
	quit(0)
