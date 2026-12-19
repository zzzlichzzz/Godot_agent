@tool
extends RefCounted

# Executes normalized edit_scene/create_scene on Godot's main editor thread.
# Python validates JSON and coordinates history; only Godot touches PackedScene.

var _plugin: EditorPlugin
# Шлюз мутаций (ЗАДАЧА 4). Исполнитель больше не решает сам, как писать
# сцену и попадёт ли правка в историю отмены: это решение принимает шлюз.
var _gate = null
# Версия истории отмены сцены на момент последнего сохранения (ЗАДАЧА 1).
var _saved_scene_versions: Dictionary = {}


func configure(plugin: EditorPlugin) -> void:
	_plugin = plugin


## Шлюз мутаций. Ставится панелью сразу после configure(); без него
## исполнитель работает как раньше, поэтому порядок подключения не важен.
func set_mutation_gate(gate) -> void:
	_gate = gate


## Сигнал EditorPlugin.scene_saved: пользователь сохранил сцену вручную, и
## авто-перезагрузка снова безопасна (ЗАДАЧА 1).
func note_scene_saved(scene_path: String) -> void:
	var editor := _editor_interface()
	var root := editor.get_edited_scene_root() if editor else null
	if root == null or str(root.get_scene_file_path()) != scene_path:
		return
	var manager := editor.get_editor_undo_redo()
	var history := manager.get_history_undo_redo(manager.get_object_history_id(root))
	if history != null:
		_saved_scene_versions[scene_path] = int(history.get_version())


func prepare(action: Dictionary, expected_hash: String) -> Dictionary:
	var target := _open_target(action, expected_hash, true)
	if not bool(target.get("ok", false)):
		return target
	var root := target.get("root") as Node
	var changes: Array[String] = []
	if str(action.get("action", "")) == "create_scene":
		changes.append("Создать корень %s (%s)" % [root.name, root.get_class()])
	var applied := _apply_operations(root, action.get("operations", []), changes)
	var semantic_hash := _semantic_hash(root, action.get("operations", [])) if bool(applied.get("ok", false)) else ""
	if root and bool(target.get("detached", false)):
		root.free()
	if not bool(applied.get("ok", false)):
		return applied
	return {"ok": true, "mode": target.get("mode", "closed"), "changes": changes,
		"semantic_hash": semantic_hash}


func execute(action: Dictionary, expected_hash: String) -> Dictionary:
	if not _t1_owned_overlay():
		return {"ok": false, "error": "rebuild_funnel_required"}
	var target := _open_target(action, expected_hash, false)
	if not bool(target.get("ok", false)):
		return _with_hash(target, str(action.get("scene", "")))
	var root := target.get("root") as Node
	var changes: Array[String] = []
	if str(action.get("action", "")) == "create_scene":
		changes.append("Создать корень %s (%s)" % [root.name, root.get_class()])
	var applied := _apply_operations(root, action.get("operations", []), changes)
	if not bool(applied.get("ok", false)):
		if root and bool(target.get("detached", false)):
			root.free()
		elif not bool(target.get("detached", false)):
			# Validation was already performed on a detached copy, but the live
			# editor tree can still diverge without changing the disk hash.
			# Never leave a partially mutated active scene after such a failure.
			reload_after_recovery(str(action.get("scene", "")))
		return _with_hash(applied, str(action.get("scene", "")))
	var semantic_hash := _semantic_hash(root, action.get("operations", []))
	var expected_semantic_hash := str(action.get("_expected_semantic_hash", ""))
	if expected_semantic_hash != "" and semantic_hash != expected_semantic_hash:
		if root and bool(target.get("detached", false)):
			root.free()
		elif not bool(target.get("detached", false)):
			reload_after_recovery(str(action.get("scene", "")))
		return _with_hash(_fail("preview_mismatch", "Результат больше не совпадает с подтверждённым предпросмотром"), str(action.get("scene", "")))
	var scene_path := str(action.get("scene", ""))
	var save_error := OK
	var target_written := false
	var staged_hash := ""
	if bool(target.get("detached", false)):
		var packed := PackedScene.new()
		save_error = packed.pack(root)
		if save_error == OK:
			if str(action.get("action", "")) == "create_scene":
				var staged := _stage_new_scene(
					packed, scene_path, str(action.get("_create_action_id", "")))
				save_error = int(staged.get("error", FAILED))
				staged_hash = str(staged.get("staged_hash", ""))
			else:
				# ЗАДАЧА 4: запись сцены идёт через шлюз — он ведёт журнал и
				# точечно обновляет файловую систему. Формат остаётся тем же
				# (PackedScene), меняется только точка принятия решения.
				save_error = _write_scene(root, scene_path)
		root.free()
	else:
		var editor := _editor_interface()
		if editor == null or not editor.has_method("save_scene"):
			return _with_hash(_fail("editor_api_unsupported", "Godot не предоставляет save_scene"), scene_path)
		if editor.has_method("mark_scene_as_unsaved"):
			editor.call("mark_scene_as_unsaved")
		var result = editor.call("save_scene")
		if result is int:
			save_error = int(result)
		# ЗАДАЧА 4 (4b): правка ЖИВОЙ сцены идёт через API Godot, поэтому её
		# место в истории отмены — там же, где у обычных правок в редакторе.
		# Одна операция агента = одна запись = одно нажатие Ctrl+Z.
		_commit_live_scene_undo(root, scene_path, changes)
	if save_error != OK:
		var failure := _with_hash(_fail("save_failed", "Godot не смог сохранить сцену: %s" % error_string(save_error)), scene_path)
		failure["target_written"] = target_written
		return failure
	return {"ok": true, "mode": target.get("mode", "closed"), "changes": changes,
		"scene_hash": staged_hash if str(action.get("action", "")) == "create_scene" else _file_hash(scene_path),
		"staged_hash": staged_hash, "target_written": target_written}


## Записать сцену через шлюз мутаций; без шлюза — тем же способом напрямую,
## чтобы исполнитель оставался рабочим и в изолированных тестах.
func _write_scene(root: Node, scene_path: String) -> Error:
	if _gate and _gate.has_method("write_scene"):
		return _gate.call("write_scene", root, scene_path)
	var packed := PackedScene.new()
	var pack_error := packed.pack(root)
	if pack_error != OK:
		return pack_error
	return ResourceSaver.save(packed, scene_path)


## Одна запись в истории отмены на одну правку живой сцены (ЗАДАЧА 4b).
##
## custom_context = корень сцены: запись попадает в историю СЦЕНЫ, а не в общую
## историю редактора, поэтому Ctrl+Z отменяет именно эту сцену и не трогает
## всё подряд. apply здесь пустой — правка уже применена и уже сохранена,
## повторять её второй раз нельзя; revert возвращает файл с диска.
func _commit_live_scene_undo(root: Node, scene_path: String,
		changes: Array[String]) -> void:
	if _gate == null or not _gate.has_method("begin_undo"):
		return
	if not _gate.call("begin_undo", "Правка агента: %s" % scene_path,
			Callable(), Callable(), root):
		return
	_gate.call("record", scene_path, _gate.WriteKind.SCENE,
		"; ".join(changes))
	_gate.call("commit_undo")


func reload_after_recovery(scene_path: String) -> void:
	var editor := _editor_interface()
	if editor and scene_path in Array(editor.get_open_scenes()):
		if _scene_reload_would_lose_edits(scene_path):
			# ЗАДАЧА 1: та же защита, что и в панели. Восстановление после
			# неудачи тоже не имеет права стирать несохранённые правки.
			push_warning("[Godot Agent] Сцена «%s» открыта с несохранёнными правками — авто-восстановление пропущено." % scene_path)
			return
		editor.reload_scene_from_path(scene_path)


## Есть ли в открытой сцене несохранённые правки пользователя.
##
## Публичного is_scene_dirty() в Godot 4.6 нет, а проверка «грязности» в
## редакторе живёт только на стороне C++. Опираемся на публичную
## версию истории отмены: у неё есть get_version(), и версия 0 означает
## «правок не было», ненулевая — «правки были». Сравнение с версией на
## момент последнего сохранения делает вывод точным там, где плагин видел
## сохранение, и осторожным там, где не видел.
##
## Историю отмены здесь только читают: писать ею сцену исполнителю нельзя,
## сцену на диск пишет PackedScene.
func _scene_reload_would_lose_edits(scene_path: String) -> bool:
	var editor := _editor_interface()
	if editor == null:
		return true
	var root := editor.get_edited_scene_root()
	if root == null or str(root.get_scene_file_path()) != scene_path:
		return false
	var manager := editor.get_editor_undo_redo()
	if manager == null:
		return true
	var history := manager.get_history_undo_redo(manager.get_object_history_id(root))
	if history == null:
		return true
	# Пустая история — правок не было. Проверять версию вместо этого нельзя:
	# у только что открытой сцены версия равна 1, хотя несохранённых правок нет.
	if int(history.get_history_count()) == 0:
		return false
	if _saved_scene_versions.has(scene_path):
		return int(_saved_scene_versions[scene_path]) != int(history.get_version())
	return true


func _editor_interface() -> EditorInterface:
	return _plugin.get_editor_interface() if _plugin else null


func _open_target(action: Dictionary, expected_hash: String, for_preview: bool) -> Dictionary:
	var scene_path := str(action.get("scene", ""))
	if not scene_path.begins_with("res://") or not scene_path.to_lower().ends_with(".tscn"):
		return _fail("scene_path", "Godot executor принимает только res://*.tscn")
	if str(action.get("action", "")) == "create_scene":
		if FileAccess.file_exists(scene_path) or DirAccess.dir_exists_absolute(ProjectSettings.globalize_path(scene_path)):
			return _fail("scene_exists", "Сцена уже существует: " + scene_path)
		return _create_detached(action)
	if scene_path == "" or not FileAccess.file_exists(scene_path):
		return _fail("scene_missing", "Сцена не найдена: " + scene_path)
	if _file_hash(scene_path) != expected_hash:
		return _fail("stale_scene", "Сцена изменилась после подготовки действия")
	var editor := _editor_interface()
	if editor == null:
		return _fail("editor_unavailable", "EditorInterface недоступен")
	var open_scenes := Array(editor.get_open_scenes())
	if scene_path in open_scenes:
		# Public EditorInterface APIs do not expose a reliable dirty-state query
		# across supported Godot 4 versions. Never risk overwriting an unsaved tab.
		return _fail("scene_open", "Сохраните и закройте сцену перед структурным изменением")
	return _load_detached(scene_path, "closed")


func _create_detached(action: Dictionary) -> Dictionary:
	var root_data: Dictionary = action.get("root", {})
	var node_class := str(root_data.get("type", ""))
	if not ClassDB.class_exists(node_class) or not ClassDB.can_instantiate(node_class) \
			or not ClassDB.is_parent_class(node_class, "Node"):
		return _fail("invalid_root_type", "Класс нельзя создать как корень Node: " + node_class)
	var created = ClassDB.instantiate(node_class)
	if not created is Node:
		return _fail("invalid_root_type", "ClassDB не создал корневой Node")
	var root := created as Node
	root.name = str(root_data.get("name", "Root"))
	if root_data.has("script"):
		var attached := _attach_script(root, {"node": ".", "script": root_data["script"], "replace_existing": false})
		if not bool(attached.get("ok", false)):
			root.free()
			return attached
	return {"ok": true, "root": root, "detached": true, "mode": "create"}


func _stage_new_scene(packed: PackedScene, scene_path: String, action_id: String) -> Dictionary:
	var absolute := ProjectSettings.globalize_path(scene_path)
	if FileAccess.file_exists(scene_path) or DirAccess.dir_exists_absolute(absolute):
		return {"error": ERR_ALREADY_EXISTS}
	if action_id.length() != 32 or not action_id.is_valid_hex_number(false):
		return {"error": ERR_INVALID_PARAMETER}
	var parent := absolute.get_base_dir()
	var make_error := DirAccess.make_dir_recursive_absolute(parent)
	if make_error != OK:
		return {"error": make_error}
	var temporary := absolute + ".agent-create-%s.tmp.tscn" % action_id
	if FileAccess.file_exists(temporary):
		DirAccess.remove_absolute(temporary)
	var save_error := ResourceSaver.save(packed, temporary)
	if save_error != OK:
		if FileAccess.file_exists(temporary):
			DirAccess.remove_absolute(temporary)
		return {"error": save_error}
	if FileAccess.file_exists(scene_path) or DirAccess.dir_exists_absolute(absolute):
		DirAccess.remove_absolute(temporary)
		return {"error": ERR_ALREADY_EXISTS}
	return {"error": OK, "staged_hash": _file_hash(temporary)}


func _load_detached(scene_path: String, mode: String) -> Dictionary:
	var resource = ResourceLoader.load(scene_path, "PackedScene", ResourceLoader.CACHE_MODE_IGNORE)
	if not resource is PackedScene:
		return _fail("load_failed", "Ресурс не является PackedScene")
	var root := (resource as PackedScene).instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	if root == null:
		return _fail("instantiate_failed", "Godot не смог инстанцировать сцену")
	return {"ok": true, "root": root, "detached": true, "mode": mode}


func _apply_operations(root: Node, operations: Array, changes: Array[String]) -> Dictionary:
	for index in range(operations.size()):
		var operation = operations[index]
		if not operation is Dictionary:
			return _fail("invalid_operation", "Операция %d не является объектом" % (index + 1))
		var result := _apply_operation(root, operation as Dictionary)
		if not bool(result.get("ok", false)):
			result["operation_index"] = index + 1
			return result
		changes.append(str(result.get("summary", operation.get("op", ""))))
	var packed := PackedScene.new()
	var pack_error := packed.pack(root)
	if pack_error != OK:
		return _fail("pack_failed", "PackedScene.pack отклонил результат: %s" % error_string(pack_error))
	return {"ok": true}


func _apply_operation(root: Node, operation: Dictionary) -> Dictionary:
	match str(operation.get("op", "")):
		"add_node":
			return _add_node(root, operation)
		"set_node_property":
			return _set_node_property(root, operation)
		"attach_script":
			return _attach_script(root, operation)
		"connect_signal":
			return _connect_signal(root, operation)
		"reparent_node":
			return _reparent_node(root, operation)
	return _fail("unknown_operation", "Неизвестная структурная операция")


func _node(root: Node, path: String) -> Node:
	if path == ".":
		return root
	return root.get_node_or_null(NodePath(path))


func _is_local(root: Node, node: Node) -> bool:
	return node == root or node.owner == root


func _add_node(root: Node, operation: Dictionary) -> Dictionary:
	var parent := _node(root, str(operation.get("parent", "")))
	if parent == null or not _is_local(root, parent):
		return _fail("invalid_parent", "Родитель не найден или принадлежит инстанцированной подсцене")
	var name := str(operation.get("name", ""))
	if parent.has_node(NodePath(name)):
		return _fail("node_exists", "Узел уже существует: " + name)
	var node_class := str(operation.get("type", ""))
	if not ClassDB.class_exists(node_class) or not ClassDB.can_instantiate(node_class) or not ClassDB.is_parent_class(node_class, "Node"):
		return _fail("invalid_node_type", "Класс нельзя создать как Node: " + node_class)
	var created = ClassDB.instantiate(node_class)
	if not created is Node:
		return _fail("invalid_node_type", "ClassDB не создал Node")
	var node := created as Node
	node.name = name
	parent.add_child(node)
	node.owner = root
	return {"ok": true, "summary": "Добавлен %s %s" % [node_class, _path(root, node)]}


func _set_node_property(root: Node, operation: Dictionary) -> Dictionary:
	var node := _node(root, str(operation.get("node", "")))
	if node == null or not _is_local(root, node):
		return _fail("node_not_local", "Узел не найден или не принадлежит этой сцене")
	var property_name := str(operation.get("property", ""))
	if property_name in ["owner", "name", "script", "scene_file_path"]:
		return _fail("property_forbidden", "Свойство меняется только специальной операцией: " + property_name)
	var property_info: Dictionary = {}
	for raw_info in node.get_property_list():
		if str(raw_info.get("name", "")) == property_name:
			property_info = raw_info
			break
	if property_info.is_empty() or (int(property_info.get("usage", 0)) & PROPERTY_USAGE_STORAGE) == 0:
		return _fail("property_missing", "Сохраняемое свойство не найдено: " + property_name)
	var decoded := _decode_variant(operation.get("value", {}))
	if not bool(decoded.get("ok", false)):
		return decoded
	var value = decoded.get("value")
	var expected_type := int(property_info.get("type", TYPE_NIL))
	if value != null and typeof(value) != expected_type:
		if expected_type == TYPE_FLOAT and typeof(value) == TYPE_INT:
			value = float(value)
		else:
			return _fail("property_type", "Тип значения не совпадает со свойством %s" % property_name)
	if not _value_matches_property(value, property_info):
		return _fail("property_type", "Значение не соответствует типу свойства %s" % property_name)
	node.set(property_name, value)
	if value is Resource and node.get(property_name) != value:
		return _fail("property_rejected", "Godot не назначил ресурс свойству %s" % property_name)
	return {"ok": true, "summary": "Изменено %s.%s" % [_path(root, node), property_name]}


func _attach_script(root: Node, operation: Dictionary) -> Dictionary:
	var node := _node(root, str(operation.get("node", "")))
	if node == null or not _is_local(root, node):
		return _fail("node_not_local", "Узел не найден или не принадлежит этой сцене")
	if node.get_script() != null and not bool(operation.get("replace_existing", false)):
		return _fail("script_exists", "У узла уже есть скрипт; replace_existing не разрешён")
	var script_path := str(operation.get("script", ""))
	var script = ResourceLoader.load(script_path, "Script", ResourceLoader.CACHE_MODE_IGNORE)
	if not script is Script:
		return _fail("script_missing", "Скрипт не загружен: " + script_path)
	var base_type := str((script as Script).get_instance_base_type())
	if base_type != "" and node.get_class() != base_type and not ClassDB.is_parent_class(node.get_class(), base_type):
		return _fail("script_base_mismatch", "Скрипт %s несовместим с %s" % [base_type, node.get_class()])
	node.set_script(script)
	return {"ok": true, "summary": "Скрипт %s назначен %s" % [script_path, _path(root, node)]}


func _connect_signal(root: Node, operation: Dictionary) -> Dictionary:
	var source := _node(root, str(operation.get("source", "")))
	var target := _node(root, str(operation.get("target", "")))
	if source == null or target == null or not _is_local(root, source) or not _is_local(root, target):
		return _fail("node_not_local", "Источник или получатель сигнала не принадлежит сцене")
	var signal_name := StringName(str(operation.get("signal", "")))
	var method_name := StringName(str(operation.get("method", "")))
	if not source.has_signal(signal_name):
		return _fail("signal_missing", "Сигнал не найден: " + str(signal_name))
	if not target.has_method(method_name):
		return _fail("method_missing", "Метод получателя не найден: " + str(method_name))
	var callable := Callable(target, method_name)
	if source.is_connected(signal_name, callable):
		return _fail("connection_exists", "Такое подключение сигнала уже существует")
	var error := source.connect(signal_name, callable, Object.CONNECT_PERSIST)
	if error != OK:
		return _fail("connect_failed", "Godot отклонил подключение: " + error_string(error))
	return {"ok": true, "summary": "Подключён %s.%s -> %s.%s" % [
		_path(root, source), signal_name, _path(root, target), method_name]}


func _reparent_node(root: Node, operation: Dictionary) -> Dictionary:
	var node := _node(root, str(operation.get("node", "")))
	var new_parent := _node(root, str(operation.get("new_parent", "")))
	if node == null or new_parent == null or node == root:
		return _fail("reparent_invalid", "Узел или новый родитель не найден")
	if not _is_local(root, node) or not _is_local(root, new_parent) or node.is_ancestor_of(new_parent):
		return _fail("reparent_ownership", "Нельзя менять ownership или создавать цикл")
	if new_parent.has_node(NodePath(str(node.name))):
		return _fail("node_exists", "У нового родителя уже есть узел с таким именем")
	var old_path := _path(root, node)
	node.reparent(new_parent, bool(operation.get("keep_global_transform", true)))
	node.owner = root
	return {"ok": true, "summary": "Перемещён %s -> %s" % [old_path, _path(root, node)]}


func _decode_variant(tagged) -> Dictionary:
	if not tagged is Dictionary:
		return _fail("value_schema", "Значение свойства не является tagged object")
	var kind := str(tagged.get("type", ""))
	var raw = tagged.get("value")
	match kind:
		"Nil": return {"ok": true, "value": null}
		"bool": return {"ok": true, "value": bool(raw)}
		"int": return {"ok": true, "value": int(raw)}
		"float": return {"ok": true, "value": float(raw)}
		"String": return {"ok": true, "value": str(raw)}
		"StringName": return {"ok": true, "value": StringName(str(raw))}
		"NodePath": return {"ok": true, "value": NodePath(str(raw))}
		"Vector2": return {"ok": true, "value": Vector2(float(raw[0]), float(raw[1]))}
		"Vector2i": return {"ok": true, "value": Vector2i(int(raw[0]), int(raw[1]))}
		"Vector3": return {"ok": true, "value": Vector3(float(raw[0]), float(raw[1]), float(raw[2]))}
		"Vector3i": return {"ok": true, "value": Vector3i(int(raw[0]), int(raw[1]), int(raw[2]))}
		"Color": return {"ok": true, "value": Color(float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))}
		"ResourcePath":
			var loaded = ResourceLoader.load(str(raw), "", ResourceLoader.CACHE_MODE_IGNORE)
			return {"ok": true, "value": loaded} if loaded is Resource else _fail("resource_load_failed", "ResourcePath не загружается")
	return _fail("value_type", "Неподдерживаемый tagged Variant: " + kind)


func _value_matches_property(value, info: Dictionary) -> bool:
	var expected := int(info.get("type", TYPE_NIL))
	if value == null:
		return expected in [TYPE_NIL, TYPE_OBJECT]
	if expected == TYPE_FLOAT and value is int:
		return true
	if typeof(value) != expected:
		return false
	if not value is Resource:
		return true
	var expected_classes := str(info.get("class_name", ""))
	if expected_classes == "" and int(info.get("hint", PROPERTY_HINT_NONE)) == PROPERTY_HINT_RESOURCE_TYPE:
		expected_classes = str(info.get("hint_string", ""))
	if expected_classes == "":
		return true
	for expected_class in expected_classes.split(",", false):
		if (value as Resource).is_class(str(expected_class).strip_edges()):
			return true
	return false


func _path(root: Node, node: Node) -> String:
	return "." if node == root else str(root.get_path_to(node))


func _semantic_hash(root: Node, operations: Array) -> String:
	var rows: Array[String] = []
	_collect_semantic_rows(root, root, rows)
	for operation in operations:
		if operation is Dictionary and str(operation.get("op", "")) == "set_node_property":
			var node := _node(root, str(operation.get("node", "")))
			var property_name := str(operation.get("property", ""))
			if node:
				rows.append("property|%s|%s|%s" % [
					_path(root, node), property_name, var_to_str(node.get(property_name))])
	rows.sort()
	return _sha256("\n".join(rows).to_utf8_buffer())


func _collect_semantic_rows(root: Node, node: Node, rows: Array[String]) -> void:
	if _is_local(root, node):
		var script_path := ""
		var script = node.get_script()
		if script is Script:
			script_path = str((script as Script).resource_path)
		rows.append("node|%s|%s|%s|%s" % [_path(root, node), node.name, node.get_class(), script_path])
		for signal_info in node.get_signal_list():
			var signal_name := StringName(str(signal_info.get("name", "")))
			for connection in node.get_signal_connection_list(signal_name):
				var callable = connection.get("callable")
				if callable is Callable and (callable as Callable).get_object() is Node:
					var target := (callable as Callable).get_object() as Node
					if _is_local(root, target):
						rows.append("signal|%s|%s|%s|%s" % [
							_path(root, node), signal_name, _path(root, target),
							(callable as Callable).get_method()])
	for child in node.get_children():
		if child is Node:
			_collect_semantic_rows(root, child as Node, rows)


func _file_hash(path: String) -> String:
	if not FileAccess.file_exists(path):
		return ""
	return _sha256(FileAccess.get_file_as_bytes(path))


func _sha256(data: PackedByteArray) -> String:
	var context := HashingContext.new()
	context.start(HashingContext.HASH_SHA256)
	context.update(data)
	return context.finish().hex_encode()


func _with_hash(result: Dictionary, scene_path: String) -> Dictionary:
	result["scene_hash"] = _file_hash(scene_path)
	return result


func _fail(code: String, message: String) -> Dictionary:
	return {"ok": false, "code": code, "error": message}

func _t1_owned_overlay() -> bool:
	var expected := OS.get_environment("GODOT_AGENT_OVERLAY_ROOT")
	return expected != "" and ProjectSettings.globalize_path("res://").simplify_path().trim_suffix("/") == expected.replace("\\", "/").simplify_path().trim_suffix("/")
