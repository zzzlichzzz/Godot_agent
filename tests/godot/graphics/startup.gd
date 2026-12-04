@tool
extends EditorPlugin
## Reproduce an invalid cached derived script without touching the user's editor.
func _enter_tree(): call_deferred("run")

func require(value, message):
	if not value:
		push_error(message)
		get_tree().quit(41)
	return value

func run():
	get_tree().create_timer(25).timeout.connect(func(): get_tree().quit(98))
	var fixture = JSON.parse_string(FileAccess.get_file_as_string("res://startup.json"))
	var client_script: Script
	if fixture.scenario == "stale_client":
		# A derived client can be parsed while the editor still has the old base.
		var base = load("res://addons/godot_agent/editor/native/modeling/client.gd")
		var current_source: String = base.source_code
		base.source_code = current_source.replace("var project_header_name := \"X-Modeling-Project\"\n", "").replace("project_header_name", "\"X-Modeling-Project\"")
		if not require(base.reload() == OK,"Old transport fixture failed to compile"): return
		print("EXPECTED_STALE_DEPENDENCY_BEGIN")
		client_script = load("res://addons/godot_agent/editor/native/graphics/client.gd")
		if not require(client_script != null and not client_script.can_instantiate(),"Fixture did not invalidate the cached graphics client"): return
		base.source_code = current_source
		if not require(base.reload() == OK,"Current transport failed to reload"): return
		print("EXPECTED_STALE_DEPENDENCY_END")
	elif fixture.scenario == "invalid_client":
		client_script = load("res://addons/godot_agent/editor/native/graphics/client.gd")
		client_script.source_code = "@tool\nextends Node\nfunc broken(:\n"
		if not require(client_script.reload() != OK,"Broken script fixture unexpectedly compiled"): return
	var host_script = load("res://addons/godot_agent/editor/native/workbench.gd")
	if not require(host_script != null and host_script.can_instantiate(),"Workbench failed to load"): return
	var host = host_script.new()
	host.theme = EditorInterface.get_editor_theme()
	get_tree().root.add_child(host)
	for index in 4: await get_tree().process_frame
	if fixture.scenario == "invalid_client":
		if not require(host.graphics.client == null and host.graphics.publication == null,"Invalid client must not be constructed"): return
		if not require(host.graphics.status != null and "client.gd" in host.graphics.status.text,"Initialization failure is not visible"): return
		if not require(host.modeling.publication != null and host._links == null,"Failed Graphics workspace broke Modeling or resource links"): return
		host.queue_free()
		await get_tree().process_frame
		print("GRAPHICS_STARTUP_DEGRADED_OK")
		get_tree().quit(0)
		return
	for workspace in [host.modeling,host.graphics]:
		if not require(workspace != null and workspace.client != null and workspace.publication != null,"Workspace initialization did not complete"): return
		if not require(workspace.publication.automatic_toggle != null,"Automatic publication wiring is absent"): return
	if not require(host.graphics.client.project_header_name == "X-Graphics-Project","Graphics lost its project scope"): return
	if not require(host.modeling.client.project_header_name == "X-Modeling-Project","Modeling scope was changed"): return
	host.queue_free()
	await get_tree().process_frame
	print("GRAPHICS_STARTUP_OK")
	get_tree().quit(0)
