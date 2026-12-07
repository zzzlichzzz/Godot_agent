extends SceneTree
var screen: Control
var window: Window

func _initialize() -> void:
	call_deferred("run")

func button(node: Node, text: String) -> Button:
	for child in node.find_children("*","Button",true,false):
		if child.text == text: return child
	return null

func wait_idle() -> void:
	var deadline := Time.get_ticks_msec()+20000
	while screen._working or screen.client.busy:
		assert(Time.get_ticks_msec()<deadline)
		await process_frame
	for i in 5: await process_frame

func dialog(title: String) -> ConfirmationDialog:
	for child in screen.get_children():
		if child is ConfirmationDialog and child.title == title: return child
	return null

func preview() -> ConfirmationDialog:
	var deadline := Time.get_ticks_msec()+20000
	while dialog("Полный preview файловой транзакции") == null:
		assert(Time.get_ticks_msec()<deadline,screen.status.text)
		await process_frame
	return dialog("Полный preview файловой транзакции")

func open_static() -> ConfirmationDialog:
	var trigger := button(screen,"Экспорт статики…")
	assert(trigger != null)
	trigger.pressed.emit()
	var deadline := Time.get_ticks_msec()+10000
	while dialog("Статические группы — только для этого экспорта") == null:
		assert(Time.get_ticks_msec()<deadline,screen.status.text)
		await process_frame
	var choice := dialog("Статические группы — только для этого экспорта")
	assert(choice != null and choice.visible)
	return choice

func select_static() -> ConfirmationDialog:
	var choice := await open_static()
	var path: LineEdit = choice.find_child("StaticExportPath",true,false)
	assert(path != null)
	path.text = "res://models/static/chest.gamodel.json"
	var count := 0
	for check in choice.find_children("*","CheckBox",true,false):
		if check.has_meta("static_group_id"):
			if check.disabled:
				assert(check.get_meta("static_group_id")=="solo" and "1" in check.text)
				assert(not check.tooltip_text.is_empty())
				continue
			check.button_pressed = true
			count += 1
	assert(count==2)
	assert(not choice.get_ok_button().disabled)
	choice.get_ok_button().pressed.emit()
	return choice

func mesh_count(node: Node) -> int:
	var result := 1 if node is MeshInstance3D else 0
	for child in node.get_children(): result += mesh_count(child)
	return result

func identified(node: Node, id: String) -> Node3D:
	if node.get_meta("gamodel_id","")==id: return node
	for child in node.get_children():
		var found := identified(child,id)
		if found != null: return found
	return null

func run() -> void:
	create_timer(65).timeout.connect(func(): quit(98))
	var fixture: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	window = Window.new()
	window.size = Vector2i(1440,900)
	root.add_child(window)
	var ui = load("res://addons/godot_agent/editor/native/modeling/workspace.gd")
	screen = ui.new()
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	window.add_child(screen)
	await process_frame
	screen.port_selector.value = int(fixture.port)
	await screen._new()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	var empty := await open_static()
	assert(empty.get_ok_button().disabled)
	for i in 3: await process_frame
	for caption in empty.find_children("*","Label",true,false):
		if caption.text.begins_with("Создайте группу"): assert(caption.size.x>300,str(caption.size))
	empty.get_cancel_button().pressed.emit()
	await process_frame
	await screen.edit([
		{"op":"add","id":"body","type":"group"},
		{"op":"add","id":"front","type":"box","parent":"body","position":[0,.4,-.4],"geometry":{"size":[1.2,.6,.08]}},
		{"op":"add","id":"back","type":"box","parent":"body","position":[0,.4,.4],"geometry":{"size":[1.2,.6,.08]}},
		{"op":"add","id":"lid","type":"group","position":[0,.78,0]},
		{"op":"add","id":"panel","type":"box","parent":"lid","geometry":{"size":[1.2,.08,.9]}},
		{"op":"add","id":"band","type":"box","parent":"lid","position":[.3,.065,0],"geometry":{"size":[.08,.04,.9]}},
		{"op":"pivot","id":"lid","value":[0,-.04,.45]},
		{"op":"add","id":"solo","type":"group"},
		{"op":"add","id":"single","type":"box","parent":"solo","position":[2,0,0]}
	])
	var revision: int = screen.client.revision
	assert(screen.publication.automatic_enabled)
	# A server refusal preserves the user's path/selection; no files or plan.
	var refused := await open_static()
	var input: LineEdit = refused.find_child("StaticExportPath",true,false)
	input.text = "invalid-path"
	for check in refused.find_children("*","CheckBox",true,false):
		if not check.disabled: check.button_pressed = true
	refused.get_ok_button().pressed.emit()
	await wait_idle()
	assert(refused.visible and input.text=="invalid-path")
	assert(not refused.get_ok_button().disabled)
	refused.get_cancel_button().pressed.emit()
	await process_frame
	# Explicit static selection must still show before/after, despite ordinary
	# autosave permission being ON. First cancel proves it has no file effect.
	await select_static()
	var first := await preview()
	assert(first.find_child("StaticOneShotNotice",true,false) is Label)
	assert(not FileAccess.file_exists("res://models/static/chest.gamodel.json"))
	assert(not FileAccess.file_exists("res://models/static/chest.tscn"))
	first.get_cancel_button().pressed.emit()
	await wait_idle()
	await select_static()
	var prepared := await preview()
	prepared.hide(); prepared.queue_free() # keep PREPARED for renewal/recovery
	var before: Dictionary = await screen.client.command("publish_list")
	var old_plan: Dictionary = {}
	for row in before.result.items:
		if row.state=="PREPARED": old_plan = row
	assert(not old_plan.is_empty() and old_plan.confirmation_available)
	await screen._connect_server()
	screen.sessions.select(0)
	await screen._recover()
	var records: Dictionary = await screen.client.command("publish_list")
	var stale: Dictionary = {}
	for row in records.result.items:
		if row.plan_id==old_plan.plan_id: stale = row
	assert(not stale.confirmation_available and stale.reprepare.merge_groups==old_plan.optimization.static_groups)
	assert(stale.reprepare.include_preview)
	# Reprepare preserves the shown old option, not a newly disabled default.
	screen.publication.preview_toggle.button_pressed = false
	await screen.publication.show_preview(stale)
	var viewing := await preview()
	var notice: Label = viewing.find_child("RecoveredViewOnlyNotice",true,false)
	assert(notice!=null and notice.is_visible_in_tree() and not notice.clip_text)
	assert(viewing.get_ok_button().disabled)
	var retry: Button = viewing.find_child("RepreparePublication",true,false)
	assert(retry != null and not retry.disabled)
	retry.pressed.emit()
	await process_frame
	var confirmed := await preview()
	assert(confirmed != viewing and not confirmed.get_ok_button().disabled)
	assert(confirmed.get_ok_button().text=="Подтвердить запись всех 3 файлов")
	assert(not FileAccess.file_exists("res://models/static/chest.tscn"))
	confirmed.get_ok_button().pressed.emit()
	await wait_idle()
	assert(FileAccess.file_exists("res://models/static/chest.gamodel.json"),screen.status.text)
	assert(FileAccess.file_exists("res://models/static/chest.tscn"),screen.status.text)
	var viewer_path := "res://model_previews/"+str(screen.client.identity.model_id)+"/preview.tscn"
	assert(FileAccess.file_exists(viewer_path) and load(viewer_path) is PackedScene)
	var source: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://models/static/chest.gamodel.json"))
	assert(source.elements.size()==8)
	var ids: Array = []
	for row in source.elements:
		ids.append(row.id)
		assert(row.type != "mesh")
	for id in ["front","back","panel","band"]: assert(ids.has(id))
	var packed: PackedScene = load("res://models/static/chest.tscn")
	assert(packed != null)
	var model: Node3D = packed.instantiate()
	root.add_child(model)
	assert(mesh_count(model)==3)
	var body := identified(model,"body")
	var lid := identified(model,"lid")
	var fixed := body.global_transform
	var pivot := lid.position
	lid.rotation_degrees.x = 75
	assert(body.global_transform.is_equal_approx(fixed) and lid.position.is_equal_approx(pivot))
	model.queue_free()
	assert(screen.client.revision==revision)
	assert(screen._elements.has("front") and screen._elements.has("panel"))
	for i in 6:
		await process_frame
		await RenderingServer.frame_post_draw
	assert(window.get_texture().get_image().save_png(fixture.screenshot)==OK)
	var plans: Dictionary = await screen.client.command("publish_list",{})
	assert(plans.ok)
	var committed: Dictionary = {}
	for plan in plans.result.items:
		if plan.state == "COMMITTED": committed = plan
	assert(not committed.is_empty(),str(plans))
	screen.publication._confirm_rollback(committed)
	var rollback := dialog("Откат записанных файлов")
	assert(rollback != null)
	rollback.get_ok_button().pressed.emit()
	await wait_idle()
	assert(not FileAccess.file_exists("res://models/static/chest.gamodel.json"))
	assert(not FileAccess.file_exists("res://models/static/chest.tscn"))
	assert(not FileAccess.file_exists(viewer_path))
	print("MODELING_STATIC_PUBLICATION_NATIVE_OK")
	quit(0)
