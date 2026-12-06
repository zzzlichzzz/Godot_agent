@tool
extends EditorPlugin
## Exercises the actual plugin, never reparents/reorders private editor nodes.
var root: Window:
	get: return get_tree().root
var process_frame: Signal:
	get: return get_tree().process_frame

func create_timer(seconds): return get_tree().create_timer(seconds)
func quit(code = 0): get_tree().quit(code)

func _enter_tree():
	root.show()
	call_deferred("check_plugin")

func screens():
	var found=[]
	for node in EditorInterface.get_editor_main_screen().get_children():
		if node.get_script()!=null and node.get_script().resource_path.ends_with("/native/workbench.gd") and not node.is_queued_for_deletion():
			found.append(node)
	return found

func wait_frames(count):
	for n in range(count): await process_frame

func check_plugin():
	create_timer(45).timeout.connect(func(): quit(98))
	EditorInterface.get_editor_settings().set_setting("interface/editor/editor_language","ru")
	EditorInterface.set_plugin_enabled("godot_agent",true)
	await wait_frames(12)
	print("MODELING_MAIN_SCREEN_STAGE=enabled")
	var active=screens()
	assert(active.size()==1,"Actual plugin must register exactly one modeling screen")
	EditorInterface.set_main_screen_editor("Мастерская")
	await wait_frames(8)
	assert(active[0].is_visible_in_tree())
	if active[0].size.y < EditorInterface.get_editor_main_screen().size.y * .8:
		push_error("Modeling workspace does not fill its actual main-screen container")
		EditorInterface.set_plugin_enabled("godot_agent",false)
		await wait_frames(3)
		quit(36); return
	var modeling = active[0].modeling
	assert(modeling.viewport!=null and modeling.tree!=null and modeling.inspector!=null)
	assert(modeling.viewport.view.size.x<=1024 and modeling.viewport.view.size.y<=1024)
	assert(modeling.size.y >= active[0].size.y*.8)
	active[0].current_tab = 1
	await wait_frames(4)
	assert(active[0].graphics.is_visible_in_tree() and not modeling.is_visible_in_tree())
	assert(active[0].graphics.canvas != null and active[0].graphics.size.y >= active[0].size.y*.8)
	active[0].current_tab = 0
	await wait_frames(4)
	assert(modeling.is_visible_in_tree() and not active[0].graphics.is_visible_in_tree())
	print("MODELING_MAIN_SCREEN_STAGE=tabs_checked")
	var labels=[]
	for button in EditorInterface.get_base_control().find_children("*","Button",true,false):
		if button.is_visible_in_tree() and button.text in ["2D","3D","Скрипт","Script","Игра","Game","AssetLib","Библиотека ассетов","Мастерская","Workbench"]:
			labels.append({"text":button.text,"x":button.global_position.x,"y":button.global_position.y})
	var fixture=JSON.parse_string(FileAccess.get_file_as_string("res://capture.json"))
	assert(labels.any(func(label): return label.text=="Мастерская"),str(labels))
	print("MODELING_MAIN_SCREEN_STAGE=capture")
	# Godot's low-processor-usage editor may stop drawing while waiting for a draw.
	# Force an actual frame rather than waiting on an event that need not occur.
	RenderingServer.force_draw()
	assert(root.get_texture().get_image().save_png(fixture.image)==OK)
	print("MODELING_MAIN_SCREEN_STAGE=captured")
	EditorInterface.set_plugin_enabled("godot_agent",false)
	await wait_frames(8)
	assert(screens().is_empty(),"Disable must remove its workspace")
	EditorInterface.set_plugin_enabled("godot_agent",true)
	await wait_frames(12)
	assert(screens().size()==1,"Reenable must not duplicate workspace")
	EditorInterface.set_plugin_enabled("godot_agent",false)
	await wait_frames(8)
	assert(screens().is_empty())
	var evidence=FileAccess.open(fixture.evidence,FileAccess.WRITE)
	evidence.store_string(JSON.stringify({"single_workspace":true,"reenabled":true,"tabs":labels}))
	evidence.close()
	print("MODELING_MAIN_SCREEN_OK")
	quit(0)
