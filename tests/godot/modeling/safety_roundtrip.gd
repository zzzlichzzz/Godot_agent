@tool
extends EditorPlugin
## Mathematical reports are not renderer certification. All projects/geometry are disposable.
var screen: Control
var window: Window
var fixture: Dictionary
var evidence := {"images_transmitted":false}
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func _enter_tree() -> void:
	root.show()
	call_deferred("run")

func save_evidence() -> void:
	var file := FileAccess.open("res://safety-evidence.json",FileAccess.WRITE)
	file.store_string(JSON.stringify(evidence,"  ")); file.close()

func press(button: Button) -> Dictionary:
	var received: Array = []
	var observe := func(answer): received.append(answer)
	screen.safety.completed.connect(observe,CONNECT_ONE_SHOT)
	button.pressed.emit()
	while received.is_empty(): await process_frame
	return received[0]

func preview_decision(approved: bool) -> Dictionary:
	var received: Array = []
	var observe := func(answer): received.append(answer)
	screen.safety.completed.connect(observe,CONNECT_ONE_SHOT)
	var dialog: ConfirmationDialog = screen.safety._preview.dialog
	if approved: dialog.get_ok_button().pressed.emit()
	else: dialog.get_cancel_button().pressed.emit()
	while received.is_empty(): await process_frame
	return received[0]

func run() -> void:
	get_tree().create_timer(60).timeout.connect(func(): get_tree().quit(98))
	var controls_width := int(OS.get_environment("GODOT_AGENT_SAFETY_CONTROLS_WIDTH"))
	fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	window = Window.new(); window.size = Vector2i(controls_width,720 if controls_width==960 else 960) if controls_width>0 else Vector2i(1440,960)
	window.gui_embed_subwindows = true
	window.transient = true; window.exclusive = true; root.add_child(window)
	screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	screen.theme = EditorInterface.get_editor_theme()
	window.add_child(screen); screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	screen.port_selector.value = fixture.port
	await screen._new()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	assert(screen.get("safety")!=null,"Real native safety controls must be installed")
	var operations: Array = [
		{"op":"add","id":"body","type":"box","position":[0,.2,0],"geometry":{"size":[1,.4,1]}},
		{"op":"add","id":"decor","type":"box","position":[0,.38,0],"geometry":{"size":[.25,.04,.25]}}]
	if controls_width>0: operations.append({"op":"add","id":"hinge","type":"group","name":"Explicit declared hinge"})
	await screen.edit(operations)
	await screen._viewport_selection("decor")
	var revision: int = screen.client.revision
	var original: Dictionary = screen._elements.duplicate(true)
	screen.safety.open()
	assert(not screen.safety.gate_enabled and not screen.safety._gate.button_pressed)
	if controls_width>0:
		await check_controls(controls_width)
		await finish()
		return
	var reported: Dictionary = await press(screen.safety._evaluate)
	assert(reported.ok and screen.client.revision==revision,str(reported))
	assert(screen._elements==original and screen.safety._report.qualification=="unsafe")
	assert(screen.safety._report.renderer_evidence=="not_attested")
	assert(screen.safety._summary.text.contains("не подтверждён"),screen.safety._summary.text)
	evidence["before_report"] = screen.safety._report.duplicate(true)
	# Address an actual positive-area face finding, and explicitly choose its two owners.
	var index := -1
	for i in screen.safety._report.findings.size():
		if screen.safety._report.findings[i].code=="same_facing_overlap": index=i; break
	assert(index>=0,str(screen.safety._report))
	screen.safety._findings.select(index)
	for i in screen.safety._reference.item_count:
		if screen.safety._reference.get_item_metadata(i)=="body": screen.safety._reference.select(i)
	assert(screen.safety._selected.get_item_metadata(screen.safety._selected.selected)=="decor")
	var prepared: Dictionary = await press(screen.safety._repair)
	assert(prepared.ok and screen.safety._preview.dialog.visible,str(prepared))
	assert(screen.client.revision==revision and screen._elements==original,"Preview changed the working source")
	assert(screen.safety._preview.dialog.title.contains("ремонт"))
	assert(screen.safety._preview.dialog.find_child("SafetyRepairNotice",true,false)!=null)
	var declined: Dictionary = await preview_decision(false)
	assert(declined.ok and screen.client.revision==revision and screen._elements==original,str(declined))
	evidence["rejected_no_effect"] = true
	await press(screen.safety._repair)
	var accepted: Dictionary = await preview_decision(true)
	assert(accepted.ok and accepted.applied and screen.client.revision==revision+1,str(accepted))
	assert(screen._elements.body==original.body and screen._elements.decor!=original.decor)
	assert(screen.safety._report.renderer_evidence=="not_attested")
	evidence["after_report"] = screen.safety._report.duplicate(true)
	await screen._history("undo")
	assert(screen._elements==original,"One Undo must restore the complete source, not only the viewport")
	evidence["repair_undo"] = true
	# A historical report/draft cannot silently repair a newer revision.
	var stale: Dictionary = await press(screen.safety._repair)
	assert(not stale.ok and stale.kind=="stale_plan",str(stale))
	await press(screen.safety._evaluate)
	await press(screen.safety._repair)
	await screen.edit([{"op":"set","id":"body","changes":{"name":"Manual edit after preview"}}])
	var conflicted: Dictionary = await preview_decision(true)
	assert(not conflicted.ok and conflicted.kind in ["stale_plan","conflict"],str(conflicted))
	assert(screen._elements.body.name=="Manual edit after preview" and screen._elements.decor==original.decor)
	screen.safety._preview.queue_free(); screen.safety._preview = null
	# Opt-in must be enforced by backend before serializer/files; the UI makes no safe claim.
	screen.safety._dialog.hide()
	screen.safety.set_gate(true)
	var blocked: bool = await screen.publication.prepare("res://models/safety/model.gamodel.json")
	assert(not blocked and not DirAccess.dir_exists_absolute("res://models"),screen.status.text)
	var plans: Dictionary = await screen.client.command("publish_list")
	assert(plans.ok and plans.result.items.is_empty(),str(plans))
	evidence["gated_export_blocked"] = true
	evidence["gate_status"] = screen.status.text
	screen.safety.set_gate(false)
	screen.publication.set_automatic(false)
	assert(await screen.publication.prepare("res://models/safety/model.gamodel.json"),screen.status.text)
	var preview: ConfirmationDialog
	for child in screen.get_children():
		if child is ConfirmationDialog and child.title=="Полный preview файловой транзакции": preview=child
	assert(preview!=null and preview.visible and not preview.get_ok_button().disabled)
	# Enabling the gate after an ordinary preview cannot apply its older permission.
	screen.safety.set_gate(true)
	preview.get_ok_button().pressed.emit()
	while screen._working: await process_frame
	assert(not DirAccess.dir_exists_absolute("res://models") and screen.status.text.contains("stale_plan"),screen.status.text)
	screen.safety.set_gate(false)
	assert(await screen.publication.prepare("res://models/safety/model.gamodel.json"),screen.status.text)
	for child in screen.get_children():
		if child is ConfirmationDialog and child.visible and child.title=="Полный preview файловой транзакции": preview=child
	preview.get_cancel_button().pressed.emit()
	while screen._working: await process_frame
	assert(not DirAccess.dir_exists_absolute("res://models"))
	evidence["ordinary_export_available"] = true
	evidence["renderer_evidence"] = screen.safety._report.renderer_evidence
	await finish()

func check_controls(width: int) -> void:
	for frame in 8: await process_frame
	var safety: Node = screen.safety
	var bounds := Rect2(Vector2.ZERO,Vector2(safety._dialog.size))
	var owner_bounds := Rect2(Vector2.ZERO,Vector2(window.size))
	var layout := {"owner_size":window.size,"dialog_size":safety._dialog.size,"dialog_position":safety._dialog.position,"critical":[]}
	var form_scroll: ScrollContainer = safety._dialog.find_child("SafetyFormScroll",true,false)
	layout["minima"]=[]
	for control in [safety._dialog.find_child("AgentDialogSurface",true,false),safety._dialog.find_child("SafetyDialogBody",true,false),form_scroll,form_scroll.get_child(0)]+Array(form_scroll.get_child(0).get_children()):
		if control is Control: layout.minima.append({"name":control.name,"class":control.get_class(),"size":control.size,"minimum":control.get_combined_minimum_size()})
	for control in [safety._evaluate,safety._repair,safety._gate,safety._dialog.get_ok_button()]:
		var rect: Rect2 = control.get_global_rect()
		rect.position+=Vector2(safety._dialog.position)
		layout.critical.append({"name":control.name,"owner_rect":rect})
	evidence["layout"]=layout; save_evidence()
	print("SAFETY_LAYOUT="+JSON.stringify(layout))
	for control in [safety._evaluate,safety._repair,safety._gate,safety._dialog.get_ok_button()]:
		assert(bounds.encloses(control.get_global_rect()),"Critical action outside dialog: "+str(control.get_global_rect()))
		var owner_rect: Rect2 = control.get_global_rect()
		owner_rect.position+=Vector2(safety._dialog.position)
		assert(owner_bounds.encloses(owner_rect),"Critical action outside visible owner: "+str(owner_rect))
	for name in ["SafetyQualificationNotice","SafetyGateNotice"]:
		var notice: Label = safety._dialog.find_child(name,true,false)
		assert(notice!=null and notice.is_visible_in_tree() and bounds.encloses(notice.get_global_rect()))
		var owner_rect: Rect2 = notice.get_global_rect()
		owner_rect.position+=Vector2(safety._dialog.position)
		assert(owner_bounds.encloses(owner_rect),"Critical notice outside visible owner: "+name)
		var parent := notice.get_parent()
		while parent!=safety._dialog:
			assert(not parent is ScrollContainer,"Critical notice must remain outside report/form scrolling")
			parent=parent.get_parent()
	assert(safety._repair.disabled,"No report means no repair authority")
	var original: Dictionary = screen._elements.duplicate(true)
	var revision: int = screen.client.revision
	safety._motion.button_pressed=true
	safety._axis.select(2); safety._axis.item_selected.emit(2)
	safety._minimum.value=-15
	assert(safety.request_data.motions==[{"group":"hinge","axis":"z","min_deg":-15.0,"max_deg":98.0}])
	safety._dialog.hide()
	screen.publication.set_automatic(false)
	assert(await screen.publication.prepare("res://models/controls/model.gamodel.json"),screen.status.text)
	var preview: ConfirmationDialog
	for child in screen.get_children():
		if child is ConfirmationDialog and child.visible and child.title=="Полный preview файловой транзакции": preview=child
	assert(preview!=null)
	safety._gate.button_pressed=true
	assert(safety.gate_enabled)
	preview.get_ok_button().pressed.emit()
	while screen._working: await process_frame
	assert(screen.status.text.contains("stale_plan") and not DirAccess.dir_exists_absolute("res://models"),screen.status.text)
	assert(screen._elements==original and screen.client.revision==revision)
	evidence.merge({"controls_width":width,"source_unchanged":true,"permission_change_blocked":true})
	safety.open()
	assert(safety._gate.button_pressed)
	for frame in 8: await process_frame

func finish() -> void:
	screen.viewport.fit(screen._state.summary.bounds)
	await process_frame; RenderingServer.force_draw()
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	evidence["complete"] = true; save_evidence()
	window.exclusive=false; root.show(); window.hide(); root.grab_focus()
	for frame in 8: await process_frame
	window.queue_free(); screen=null
	for frame in 8: await process_frame
	print("MODELING_SAFETY_NATIVE_OK")
	get_tree().quit(0)
