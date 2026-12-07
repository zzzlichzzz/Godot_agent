@tool
extends EditorPlugin
## Production native preview/decision -> installed HTTP -> Godot files and recovery.
const TARGET := "res://models/chest/chest.gamodel.json"
const SCENE := "res://models/chest/chest.tscn"
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("check_publication")

func idle(screen):
	await process_frame
	while screen._working or screen.client.busy:
		await process_frame
	await process_frame

func preview_dialog(screen):
	for child in screen.get_children():
		if child is ConfirmationDialog and child.visible and child.title == "Полный preview файловой транзакции":
			return child
	return null

func check_publication():
	create_timer(65).timeout.connect(func(): quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://connection.json"))
	AgentServer._token_cache = fixture.token
	var window = Window.new()
	window.title = "Modeling isolated publication test"
	window.size = Vector2i(1440,900)
	window.transient = true
	window.exclusive = true
	root.add_child(window)
	var screen = load("res://addons/godot_agent/editor/native/modeling/workspace.gd").new()
	window.add_child(screen)
	screen.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	await process_frame
	assert(screen.publication.automatic_enabled,"Artwork permission must default on")
	assert(screen.publication.preview_enabled and screen.publication.preview_toggle.button_pressed)
	screen.publication.automatic_toggle.button_pressed = false
	screen.port_selector.value = int(fixture.port)
	await screen._new()
	assert(not screen.client.identity.is_empty(),screen.status.text)
	var operations = [
		{"op":"add","id":"body","name":"Корпус","type":"box","position":[0,.4,0],"geometry":{"size":[1.2,.6,.8]}},
		{"op":"add","id":"lid","name":"Крышка","type":"box","position":[0,.75,0],"geometry":{"size":[1.2,.1,.8]}},
		{"op":"pivot","id":"lid","value":[0,-.05,.4]}]
	for x in [-.5,.5]:
		for z in [-.3,.3]:
			operations.append({"op":"add","id":"leg%d" % operations.size(),"type":"box",
				"position":[x,.05,z],"geometry":{"size":[.1,.1,.1]}})
	await screen.edit(operations)
	assert(screen._elements.size()==6,screen.status.text)
	var original_identity = screen.client.identity.duplicate(true)
	var viewer_path: String = "res://model_previews/"+original_identity.model_id+"/preview.tscn"
	# Opt-out prepares only the legacy pair and never deletes earlier previews.
	screen.publication.preview_toggle.button_pressed = false
	await screen.publication.prepare(TARGET)
	var opted_out = preview_dialog(screen)
	assert(opted_out != null and opted_out.find_children("*","TextEdit",true,false).size()==4)
	opted_out.get_cancel_button().pressed.emit()
	await idle(screen)
	assert(not FileAccess.file_exists(viewer_path) and not FileAccess.file_exists(TARGET))
	screen.publication.preview_toggle.button_pressed = true
	# Changing the setting even back to its old value invalidates an open decision.
	await screen.publication.prepare(TARGET)
	var drifted = preview_dialog(screen)
	assert(drifted != null)
	screen.publication.preview_toggle.button_pressed = false
	screen.publication.preview_toggle.button_pressed = true
	drifted.get_ok_button().pressed.emit()
	await idle(screen)
	assert(not FileAccess.file_exists(TARGET) and not FileAccess.file_exists(viewer_path))
	await screen.publication.prepare(TARGET)
	var preview = preview_dialog(screen)
	assert(preview!=null,screen.status.text)
	assert(preview.find_children("*","TextEdit",true,false).size()==6)
	assert(not FileAccess.file_exists(TARGET) and not FileAccess.file_exists(SCENE))
	assert(not DirAccess.dir_exists_absolute("res://models"))
	preview.get_cancel_button().pressed.emit()
	await idle(screen)
	assert(not FileAccess.file_exists(TARGET) and not FileAccess.file_exists(SCENE),screen.status.text)
	assert(screen._state.dirty)
	await screen.publication.prepare(TARGET)
	preview = preview_dialog(screen)
	assert(preview!=null,screen.status.text)
	for frame in range(4):
		await process_frame
		await RenderingServer.frame_post_draw
	if preview.size.x>window.size.x or preview.size.y>window.size.y:
		push_error("Publication preview exceeds its owned window: %s > %s" % [preview.size,window.size])
		window.queue_free()
		await process_frame
		quit(35)
		return
	assert(preview.get_texture().get_image().save_png(fixture.screenshot)==OK)
	assert(screen.viewport.view.get_texture().get_image().save_png(fixture.viewport_screenshot)==OK)
	preview.get_ok_button().pressed.emit()
	await idle(screen)
	assert(FileAccess.file_exists(TARGET) and FileAccess.file_exists(SCENE),screen.status.text)
	assert(FileAccess.file_exists(viewer_path))
	assert(load(viewer_path) is PackedScene)
	assert(not screen._state.dirty,screen.status.text)
	var raw_source = FileAccess.get_file_as_bytes(TARGET)
	var raw_scene = FileAccess.get_file_as_bytes(SCENE)
	var source = JSON.parse_string(raw_source.get_string_from_utf8())
	assert(source.model_id==original_identity.model_id and source.elements.size()==6)
	var packed = ResourceLoader.load(SCENE,"PackedScene",ResourceLoader.CACHE_MODE_IGNORE)
	assert(packed is PackedScene)
	var instance = packed.instantiate()
	assert(instance.get_meta("gamodel_id")==original_identity.model_id)
	assert(instance.find_children("*","MeshInstance3D",true,false).size()==6)
	var lid = null
	for part in instance.get_children():
		if part.get_meta("gamodel_id")=="lid": lid = part
	assert(lid!=null and lid.get_meta("gamodel_pivot")==Vector3(0,-.05,.4))
	assert(lid.get_child(0).position.is_equal_approx(Vector3(0,.05,-.4)))
	instance.free()
	packed = null
	var records = await screen.client.command("publish_list")
	assert(records.get("ok",false),str(records))
	var committed = {}
	for plan in records.result.items:
		if plan.state=="COMMITTED": committed=plan
	assert(not committed.is_empty())
	var replay = await screen.client.command("publish_confirm",{
		"plan_id":committed.plan_id,"digest":committed.digest,"approved":true})
	assert(replay.get("ok",false),str(replay))
	assert(FileAccess.get_file_as_bytes(TARGET)==raw_source and FileAccess.get_file_as_bytes(SCENE)==raw_scene)
	await screen._finish_close(false)
	assert(screen.client.identity.is_empty(),screen.status.text)
	var opened = await screen.client.command("open",{
		"request_id":screen.client.request_id(),"chat_id":"manual","path":TARGET})
	assert(opened.get("ok",false),str(opened))
	await screen.refresh()
	assert(screen.client.identity.session_id!=original_identity.session_id)
	assert(screen._elements.has("lid") and not screen._state.dirty)
	# Reopening keeps receipts, not the old session's authority to confirm writes.
	var original_plan = committed.duplicate(true)
	var foreign = await screen.client.command("publish_confirm",{
		"plan_id":original_plan.plan_id,"digest":original_plan.digest,"approved":true})
	assert(not foreign.get("ok",false))
	# Prepare a replacement in this session, commit, and roll it back exactly.
	await screen.publication.prepare(TARGET)
	preview=preview_dialog(screen)
	assert(preview!=null,screen.status.text)
	preview.get_ok_button().pressed.emit()
	await idle(screen)
	records=await screen.client.command("publish_list")
	assert(records.get("ok",false),str(records))
	committed={}
	for plan in records.result.items:
		if plan.state=="COMMITTED" and plan.plan_id!=original_plan.plan_id: committed=plan
	assert(not committed.is_empty())
	screen.publication._confirm_rollback(committed)
	var rollback = null
	for child in screen.get_children():
		if child is ConfirmationDialog and child.title=="Откат записанных файлов": rollback=child
	assert(rollback!=null)
	rollback.get_ok_button().pressed.emit()
	await idle(screen)
	assert(FileAccess.get_file_as_bytes(TARGET)==raw_source and FileAccess.get_file_as_bytes(SCENE)==raw_scene)
	# A second explicit rollback removes only the original transaction's creations.
	screen.publication._confirm_rollback(original_plan)
	rollback=null
	for child in screen.get_children():
		if child is ConfirmationDialog and child.title=="Откат записанных файлов": rollback=child
	assert(rollback!=null)
	rollback.get_ok_button().pressed.emit()
	await idle(screen)
	assert(not FileAccess.file_exists(TARGET) and not FileAccess.file_exists(SCENE),screen.status.text)
	assert(not FileAccess.file_exists(viewer_path))
	assert(not DirAccess.dir_exists_absolute("res://model_previews"))
	assert(not DirAccess.dir_exists_absolute("res://models"))
	window.queue_free()
	screen = null
	preview = null
	rollback = null
	await process_frame
	await process_frame
	print("MODELING_NATIVE_PUBLICATION_OK")
	quit(0)
