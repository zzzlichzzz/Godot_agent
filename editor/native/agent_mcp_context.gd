@tool
extends Timer
## Only the ADR-0134 projection, to a private local request directory outside the project.

const STATE_ENV := "GODOT_AGENT_MCP_EDITOR_STATE"
const MAX_REQUESTS := 32
const MAX_ITEMS := 32
const MAX_PATH := 1024
const MAX_REPLY := 128 * 1024

var _mailbox := ""
var diagnostics: EditorDebuggerPlugin = null


func _ready() -> void:
	var raw := OS.get_environment(STATE_ENV).replace("\\", "/")
	if raw.is_empty() or raw.begins_with("//") or raw.contains("://") or not raw.is_absolute_path():
		return
	var state := _normalized(raw)
	var root := _normalized(ProjectSettings.globalize_path("res://"))
	var project := root.to_lower() if OS.has_feature("windows") else root
	var location := state.to_lower() if OS.has_feature("windows") else state
	if (location == project or location.begins_with(project + "/")
			or project.begins_with(location + "/") or not _plain_directory(state)):
		return
	_mailbox = state.path_join("mcp-" + project.sha256_text().left(32))
	timeout.connect(_poll)
	start(0.2)


func _normalized(path: String) -> String:
	return path.replace("\\", "/").simplify_path().trim_suffix("/")


func _plain_directory(path: String) -> bool:
	var cursor := path
	while not cursor.is_empty():
		var base := cursor.get_base_dir()
		if base == cursor or base.is_empty() or cursor.ends_with(":"):
			break
		var parent := DirAccess.open(base)
		if parent == null or parent.is_link(cursor.get_file()):
			return false
		cursor = base
	return DirAccess.dir_exists_absolute(path)


func _poll() -> void:
	var mailbox := DirAccess.open(_mailbox)
	if mailbox == null or mailbox.list_dir_begin() != OK:
		return
	for i in range(MAX_REQUESTS):
		var name := mailbox.get_next()
		if name.is_empty():
			break
		if name.begins_with("req-") and mailbox.current_is_dir() and not mailbox.is_link(name):
			_answer(_mailbox.path_join(name))
	mailbox.list_dir_end()


func _answer(path: String) -> void:
	var reply := path.path_join("reply.json")
	if FileAccess.file_exists(reply) or not _plain_directory(path):
		return
	var directory := DirAccess.open(path)
	if directory == null or directory.is_link("request.json"):
		return
	var file := FileAccess.open(path.path_join("request.json"), FileAccess.READ)
	if file == null:
		return
	var raw := file.get_buffer(257)
	file.close()
	if raw.size() > 256:
		return
	var request: Variant = JSON.parse_string(raw.get_string_from_utf8())
	if not request is Dictionary or not request.get("expires") is float:
		return
	var expires: float = request["expires"]
	var now := Time.get_unix_time_from_system()
	if not (now <= expires and expires <= now + 2.0):
		return
	var data: Dictionary
	match request.get("section"):
		"editor": data = _editor_snapshot()
		"runtime": data = {"running": EditorInterface.is_playing_scene()}
		"editor_metadata": data = {"ready": true}
		"diagnostics": data = _diagnostics_snapshot()
		_: return
	var bytes := JSON.stringify(data).to_utf8_buffer()
	if bytes.size() > MAX_REPLY or Time.get_unix_time_from_system() > expires:
		return
	var temp := path.path_join("reply-" + Crypto.new().generate_random_bytes(16).hex_encode() + ".tmp")
	file = FileAccess.open(temp, FileAccess.WRITE)
	if file == null:
		return
	var written := file.store_buffer(bytes)
	file.close()
	if not written or DirAccess.rename_absolute(temp, reply) != OK:
		DirAccess.remove_absolute(temp)


func _diagnostics_snapshot() -> Dictionary:
	if OS.get_environment("GODOT_AGENT_MCP_DIAGNOSTICS") != "1":
		return {"status": "diagnostics_disabled"}
	if not ClassDB.class_exists("Logger"):
		return {"status": "unsupported_engine"}
	if diagnostics == null:
		return {"status": "no_bridge"}
	return diagnostics.call("snapshot", EditorInterface.is_playing_scene())


func _editor_snapshot() -> Dictionary:
	var root := EditorInterface.get_edited_scene_root()
	var current := root.scene_file_path if is_instance_valid(root) else ""
	if not current.begins_with("res://") or current.length() > MAX_PATH:
		current = ""
	var opened: Array[String] = []
	var nodes: Array[String] = []
	for path in EditorInterface.get_open_scenes():
		if path.begins_with("res://") and path.length() <= MAX_PATH:
			opened.append(path)
		if opened.size() >= MAX_ITEMS:
			break
	if not current.is_empty():
		for node in EditorInterface.get_selection().get_selected_nodes():
			if is_instance_valid(node) and (node == root or root.is_ancestor_of(node)):
				var path := str(root.get_path_to(node))
				if path.length() <= MAX_PATH:
					nodes.append(path)
			if nodes.size() >= MAX_ITEMS:
				break
	return {"current_scene": current, "open_scenes": opened, "selected_nodes": nodes}
