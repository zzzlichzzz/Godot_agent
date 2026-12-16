@tool
extends EditorPlugin
# Primitive SDK observer in an exclusive engine overlay, not a project executor.
func _enter_tree() -> void:
	var root := ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/")
	var expected := OS.get_environment("GODOT_AGENT_OVERLAY_ROOT").replace("\\", "/")
	if expected.is_empty() or expected.simplify_path().trim_suffix("/") != root:
		return
	if not Engine.is_editor_hint() or get_script().resource_path != "res://_t1_overlay/harness.gd":
		return
	var args := OS.get_cmdline_user_args()
	if args.size() != 2 or args[0].replace("\\", "/") != root.get_base_dir().path_join("action.json"):
		return
	if args[1].replace("\\", "/") != root.get_base_dir().path_join("response.json"):
		return
	if ProjectSettings.get_setting("editor_plugins/enabled") != PackedStringArray(["res://_t1_overlay/plugin.cfg"]):
		return
	call_deferred("_run", args)

func _run(args: PackedStringArray) -> void:
	# Don't serialize the temporary registration when the SDK saves project settings.
	ProjectSettings.clear("editor_plugins/enabled")
	var action: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(args[0]))
	var kind := str(action.get("action", ""))
	var filename := "core/scene_properties.gd"
	if kind == "edit_resource": filename = "core/resource_observer.gd"
	elif kind == "edit_project_settings": filename = "agent_project_settings_executor.gd"
	var executor = load("res://_t1_overlay/" + filename).new()
	var filesystem := get_editor_interface().get_resource_filesystem()
	await get_tree().process_frame
	await get_tree().process_frame
	var deadline := Time.get_ticks_msec() + 15000
	while filesystem.is_scanning() and Time.get_ticks_msec() < deadline:
		await get_tree().process_frame
	executor.configure(self)
	# Removal needs only key presence. Seed after startup, without loading project scripts.
	if kind == "edit_project_settings":
		for key in action.get("_present_autoloads", []):
			ProjectSettings.set_setting("autoload/" + str(key), "*res://_t1_overlay/absent.gd")
	var target := str(action.get("resource", action.get("scene", "res://project.godot")))
	var expected := ""
	if FileAccess.file_exists(target):
		var file := FileAccess.open(target, FileAccess.READ)
		var context := HashingContext.new()
		context.start(HashingContext.HASH_SHA256)
		context.update(file.get_buffer(file.get_length()))
		expected = context.finish().hex_encode()
		file.close()
	var preview: Dictionary = executor.prepare(action, expected)
	var result: Dictionary = {}
	if preview.get("ok", false):
		action["_expected_semantic_hash"] = str(preview.get("semantic_hash", ""))
		action["_expected_dependency_fingerprint"] = str(preview.get("dependency_fingerprint", ""))
		result = executor.execute(action, expected)
		if result.get("ok", false) and kind == "create_scene":
			var staged := target + ".agent-create-" + str(action["_create_action_id"]) + ".tmp.tscn"
			DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(target.get_base_dir()))
			if DirAccess.rename_absolute(ProjectSettings.globalize_path(staged), ProjectSettings.globalize_path(target)) != OK:
				result = {"ok": false, "code": "overlay_publish_failed"}
	else:
		result = preview.duplicate(true)
	var report := {"preview": preview, "result": result, "editor_hint": Engine.is_editor_hint(), "editor_interface": true}
	if kind == "edit_resource": report["published_raw"] = Marshalls.raw_to_base64(executor.published_raw)
	var response := FileAccess.open(args[1], FileAccess.WRITE)
	response.store_string(JSON.stringify(report))
	response.close()
	executor = null
	get_tree().quit(0)
