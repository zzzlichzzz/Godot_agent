# editor/bridge/verbs/editors/context_snapshot.gd - статический снимок редактора:
# открытые сцены, выделение, свойства, скрипт (из agent_editor_context.gd).
# Снимок: читаются только готовые поля редактора (`EditorInterface`), разбора
# `.tscn`/`.gd` здесь нет (R-14). Поля названы как в `result_schema` словаря.
# Ревизия растёт и при Undo: возврат к прежней версии истории не оживляет план.
@tool
extends RefCounted

const MAX_PROPERTIES := 50
const MAX_TEXT := 200

static var _start_ms := Time.get_ticks_msec()
static var _revisions: Dictionary = {}
static var _dirty: Dictionary = {}
static var _versions: Dictionary = {}
static var _saved: Dictionary = {}
static var _roots: Dictionary = {}
static var _active := ""


static func uptime_s() -> float:
	return float(Time.get_ticks_msec() - _start_ms) / 1000.0


static func has_editor() -> bool:
	# Хост без редактора (`--headless -s`, харнесс `needs_live`) отдаёт заглушку
	# `EditorInterface`: синглтон есть, но у него нет ни одного метода редактора -
	# даже `has_method` («Nonexistent function 'get_current_path'», живой прогон A.1).
	# `ClassDB` признаком не годится: метаданные класса есть в обоих режимах
	# (в 4.6 — 71 метод). Поэтому признак один: мы внутри редактора.
	if not Engine.is_editor_hint():
		return false
	return EditorInterface != null and EditorInterface.has_method("get_open_scenes")


static func project_hash() -> String:
	return ProjectSettings.globalize_path("res://").md5_text()


static func scene_changed(root: Node) -> void:
	var path := root.scene_file_path if root != null else ""
	if _active != path and not _active.is_empty():
		_advance(_active)
	_active = path
	if path.is_empty():
		return
	var manager := EditorInterface.get_editor_undo_redo()
	var history := manager.get_history_undo_redo(manager.get_object_history_id(root))
	if history == null:
		return
	var identity := root.get_instance_id()
	if _roots.get(path) != identity:
		if _roots.has(path):
			_advance(path)
		_roots[path] = identity
		_versions[path] = history.get_version()
		_saved[path] = history.get_version() if history.get_history_count() == 0 else -1
		# Bind the ID only; the observer must not keep a closed scene alive.
		var observe := _observe.bind(path, identity, history.get_instance_id())
		history.version_changed.connect(observe)
	_observe(path, identity, history.get_instance_id())


static func _observe(path: String, identity: int, history_id: int) -> void:
	var history := instance_from_id(history_id) as UndoRedo
	if history == null or _roots.get(path) != identity:
		return
	var version := history.get_version()
	if _versions[path] != version:
		_advance(path)
		_versions[path] = version
	_dirty[path] = version != _saved[path]


static func scene_saved(path: String) -> void:
	_sync()
	if _versions.has(path):
		_saved[path] = _versions[path]
		_dirty[path] = false


static func _sync() -> void:
	if has_editor():
		scene_changed(EditorInterface.get_edited_scene_root())


static func _advance(path: String) -> void:
	_revisions[path] = int(_revisions.get(path, 0)) + 1


static func revision_of(path: String) -> int:
	# Ревизия сцены: та же, что отдаёт `editor_state`, — на неё опирается
	# `expected_revision` батча (`scene_executor.gd`).
	_sync()
	return int(_revisions.get(path, 0))


static func _active_scene() -> String:
	var root := EditorInterface.get_edited_scene_root()
	return root.scene_file_path if root != null else ""


static func scenes() -> Array:
	var out: Array = []
	if not has_editor():
		return out
	_sync()
	var active := _active_scene()
	for item in EditorInterface.get_open_scenes():
		var path := str(item)
		var dirty := bool(_dirty.get(path, false))
		out.append({"path": path,
			"revision": int(_revisions.get(path, 0)),
			"dirty": dirty,
			"active": not active.is_empty() and path == active,
			"unsaved_changes": 1 if dirty else 0})
	return out


static func state() -> Dictionary:
	if not has_editor():
		return {"open_scenes": [], "active_scene": null,
			"project_hash": project_hash()}
	var active := _active_scene()
	return {"open_scenes": scenes(),
		"active_scene": null if active.is_empty() else active,
		"project_hash": project_hash()}


static func selection() -> Dictionary:
	if not has_editor():
		return {"node_path": null, "scene": null, "properties": [], "script": null}
	var nodes := EditorInterface.get_selection().get_selected_nodes()
	if nodes.is_empty():
		return {"node_path": null, "scene": null, "properties": [], "script": null}
	var node: Node = nodes[0]
	var root := EditorInterface.get_edited_scene_root()
	if root == null or (node != root and not root.is_ancestor_of(node)):
		return {"node_path": null, "scene": null, "properties": [], "script": null}
	var scene := root.scene_file_path
	return {"node_path": _node_path(node, root),
		"scene": null if scene.is_empty() else scene,
		"properties": _properties(node),
		"script": _script(node)}


static func _node_path(node: Node, root: Node) -> String:
	if root == null or node == root:
		return "/root/%s" % (node.name if root == null else root.name)
	return "/root/%s/%s" % [root.name, str(root.get_path_to(node))]


static func _script(node: Node) -> Variant:
	var script = node.get_script()
	if script == null:
		return null
	var path := str(script.resource_path)
	return null if path.is_empty() else path


static func _properties(node: Node) -> Array:
	var out: Array = []
	for info in node.get_property_list():
		if out.size() >= MAX_PROPERTIES:
			break
		var name := str(info.get("name", ""))
		if name.is_empty() or name.begins_with("_") or not (int(info.get("usage", 0)) & PROPERTY_USAGE_EDITOR):
			continue
		out.append({"name": name, "type": type_string(int(info.get("type", TYPE_NIL))),
			"value": _json_safe(node.get(name))})
	return out


static func _json_safe(value: Variant) -> Variant:
	match typeof(value):
		TYPE_NIL, TYPE_BOOL, TYPE_INT, TYPE_FLOAT:
			return value
		TYPE_STRING, TYPE_STRING_NAME, TYPE_NODE_PATH:
			var text := str(value)
			return text.substr(0, MAX_TEXT)
		TYPE_VECTOR2, TYPE_VECTOR2I:
			return [value.x, value.y]
		TYPE_VECTOR3, TYPE_VECTOR3I:
			return [value.x, value.y, value.z]
		TYPE_COLOR:
			return [value.r, value.g, value.b, value.a]
		_:
			return str(value).substr(0, MAX_TEXT)
