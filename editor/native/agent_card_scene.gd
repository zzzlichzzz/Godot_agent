@tool
extends RefCounted


static func load_scene(owner_script: Script, file_name: String) -> PackedScene:
	var path := owner_script.resource_path.get_base_dir().path_join(file_name)
	if not FileAccess.file_exists(path):
		return null
	# The dock may open before EditorFileSystem has indexed the shipped sidecars.
	# Each native card references its same-name script. Never replace an existing ID.
	var script_path := path.get_basename() + ".gd"
	var uid := ResourceLoader.get_resource_uid(script_path)
	if uid != ResourceUID.INVALID_ID:
		if not ResourceUID.has_id(uid):
			ResourceUID.add_id(uid, script_path)
		elif ResourceUID.get_id_path(uid) != script_path:
			# Loading the scene by path could bind it to the other script by UID.
			push_warning("Godot Agent: UID занят другим скриптом: " + script_path)
			return null
	return load(path) as PackedScene
