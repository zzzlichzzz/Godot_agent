@tool
extends RefCounted

static func installed_server() -> String:
	var script: Script = preload("agent_server.gd")
	var native := script.resource_path.get_base_dir()
	return ProjectSettings.globalize_path(native.path_join("../../python/dist/godot_agent_server").simplify_path())

static func start(plan: String) -> int:
	if OS.get_name() != "Linux" or plan not in ["mint22", "debian"]: return -1
	var server := installed_server()
	return OS.create_process(server, ["--install-browser-deps", plan])

static func check_packages() -> int:
	if OS.get_name() != "Linux": return -1
	var server := installed_server()
	return OS.create_process(server, ["--check-browser-deps"])
