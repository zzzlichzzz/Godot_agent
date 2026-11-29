@tool
extends RefCounted

static func start(plan: String) -> int:
	if OS.get_name() != "Linux" or plan not in ["mint22", "debian"]: return -1
	var server := ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server")
	return OS.create_process(server, ["--install-browser-deps", plan])

static func check_packages() -> int:
	if OS.get_name() != "Linux": return -1
	var server := ProjectSettings.globalize_path("res://addons/godot_agent/python/dist/godot_agent_server")
	return OS.create_process(server, ["--check-browser-deps"])
